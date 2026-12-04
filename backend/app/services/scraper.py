import ipaddress
import json
import re
import socket
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB

IMAGE_MIME_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/avif": ".avif",
}

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/*,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


class URLValidationError(ValueError):
    """Raised when a URL fails format or public-network SSRF validation."""


class ImageDownloadError(RuntimeError):
    """Raised when downloading an image from a remote URL fails validation."""


def _assert_public_host(hostname: str) -> None:
    """Reject localhost, private, loopback, link-local, or reserved hosts."""
    lowered = hostname.lower().strip(".")
    if not lowered or lowered in {"localhost", "localhost.localdomain"}:
        raise URLValidationError("Localhost URLs are not allowed.")

    # Direct IP literal check first
    try:
        ip_obj = ipaddress.ip_address(lowered)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
            or ip_obj.is_unspecified
        ):
            raise URLValidationError("Private or internal IP addresses are not allowed.")
        return
    except ValueError:
        pass

    try:
        addr_info = socket.getaddrinfo(lowered, None)
    except socket.gaierror as exc:
        raise URLValidationError(f"Could not resolve hostname '{hostname}'.") from exc

    for item in addr_info:
        ip_str = item[4][0]
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
            or ip_obj.is_unspecified
        ):
            raise URLValidationError("Target host resolves to a private or internal IP address.")


def validate_public_url(raw_url: str) -> str:
    """Normalize and validate that a URL is HTTP(S) and targets a public host."""
    cleaned = raw_url.strip()
    if not cleaned:
        raise URLValidationError("URL cannot be empty.")

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise URLValidationError("URL must start with http:// or https://.")
    if not parsed.hostname:
        raise URLValidationError("URL must include a valid domain name.")

    _assert_public_host(parsed.hostname)
    return cleaned


def _extract_meta(soup: BeautifulSoup, *keys: str) -> str | None:
    for key in keys:
        tag = soup.find("meta", attrs={"property": key}) or soup.find("meta", attrs={"name": key})
        if tag and tag.get("content"):
            val = str(tag["content"]).strip()
            if val:
                return val
    return None


def _extract_json_ld(soup: BeautifulSoup) -> tuple[str | None, str | None, str | None]:
    """Extract (title, image_url, price) from JSON-LD product blocks if present."""
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue

        candidates = data if isinstance(data, list) else [data]
        if isinstance(data, dict) and isinstance(data.get("@graph"), list):
            candidates.extend(data["@graph"])

        for node in candidates:
            if not isinstance(node, dict):
                continue
            node_type = str(node.get("@type", "")).lower()
            if "product" not in node_type and "offer" not in node_type and "name" not in node:
                continue

            ld_title = node.get("name") if isinstance(node.get("name"), str) else None

            ld_image = None
            raw_img = node.get("image")
            if isinstance(raw_img, str):
                ld_image = raw_img
            elif isinstance(raw_img, list) and raw_img:
                first = raw_img[0]
                ld_image = first if isinstance(first, str) else first.get("url") if isinstance(first, dict) else None
            elif isinstance(raw_img, dict):
                ld_image = raw_img.get("url")

            ld_price = None
            offers = node.get("offers")
            offer_obj = offers[0] if isinstance(offers, list) and offers else offers
            if isinstance(offer_obj, dict):
                amount = offer_obj.get("price")
                currency = offer_obj.get("priceCurrency", "")
                if amount is not None and str(amount).strip():
                    ld_price = _format_price(str(amount).strip(), str(currency).strip())

            if ld_title or ld_image or ld_price:
                return ld_title, ld_image, ld_price

    return None, None, None


def _format_price(amount: str, currency: str = "") -> str:
    cleaned = amount.strip()
    if not cleaned:
        return ""
    if re.match(r"^[$€£¥]", cleaned):
        return cleaned
    symbols = {"USD": "$", "EUR": "€", "GBP": "£", "CAD": "CA$", "AUD": "A$"}
    symbol = symbols.get(currency.upper(), "")
    if symbol:
        return f"{symbol}{cleaned}"
    return f"{currency} {cleaned}".strip() if currency else cleaned


def _pick_fallback_image(soup: BeautifulSoup, base_url: str) -> str | None:
    for img in soup.find_all("img"):
        src = img.get("src") or img.get("data-src")
        if not src:
            continue
        src_str = str(src).strip()
        if not src_str or src_str.startswith("data:"):
            continue
        lowered = src_str.lower()
        if any(skip in lowered for skip in ("sprite", "logo", "icon", "pixel", "spacer", "badge")):
            continue
        return urljoin(base_url, src_str)
    return None


async def fetch_article_metadata(raw_url: str) -> dict:
    """Validate URL and fetch OpenGraph/HTML metadata for a wishlist item preview."""
    url = validate_public_url(raw_url)
    domain = urlparse(url).hostname or ""

    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=10.0,
            headers=DEFAULT_HEADERS,
        ) as client:
            response = await client.get(url)
    except httpx.HTTPError as exc:
        return {
            "url": url,
            "valid_format": True,
            "reachable": False,
            "title": "",
            "image_url": None,
            "price": None,
            "description": None,
            "store_domain": domain,
            "warning": f"Could not reach store automatically ({exc.__class__.__name__}). You can still fill in the details manually.",
        }

    final_url = str(response.url)
    validate_public_url(final_url)
    final_domain = urlparse(final_url).hostname or domain

    if response.status_code >= 400:
        return {
            "url": final_url,
            "valid_format": True,
            "reachable": False,
            "title": "",
            "image_url": None,
            "price": None,
            "description": None,
            "store_domain": final_domain,
            "warning": f"Store responded with status {response.status_code}. You can still enter the item details and upload a photo.",
        }

    content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type.startswith("image/"):
        filename = urlparse(final_url).path.rsplit("/", 1)[-1] or final_domain
        return {
            "url": final_url,
            "valid_format": True,
            "reachable": True,
            "title": filename,
            "image_url": final_url,
            "price": None,
            "description": None,
            "store_domain": final_domain,
            "warning": None,
        }

    soup = BeautifulSoup(response.text, "html.parser")
    ld_title, ld_image, ld_price = _extract_json_ld(soup)

    title = (
        _extract_meta(soup, "og:title", "twitter:title")
        or ld_title
        or (soup.title.string.strip() if soup.title and soup.title.string else "")
    )

    raw_image = (
        _extract_meta(soup, "og:image:secure_url", "og:image", "twitter:image", "twitter:image:src")
        or ld_image
        or _pick_fallback_image(soup, final_url)
    )
    image_url = urljoin(final_url, raw_image) if raw_image else None

    price_amount = _extract_meta(soup, "product:price:amount", "og:price:amount", "twitter:data1")
    price_currency = _extract_meta(soup, "product:price:currency", "og:price:currency") or ""
    price = _format_price(price_amount, price_currency) if price_amount else ld_price

    description = _extract_meta(soup, "og:description", "description", "twitter:description")

    warning = None
    if not title and not image_url:
        warning = "The page loaded, but no product preview tags were found. Please enter the details manually."

    return {
        "url": final_url,
        "valid_format": True,
        "reachable": True,
        "title": title[:255] if title else "",
        "image_url": image_url,
        "price": price[:60] if price else None,
        "description": description[:500] if description else None,
        "store_domain": final_domain,
        "warning": warning,
    }


def extension_for_content_type(content_type: str, fallback_url: str = "") -> str:
    """Resolve a safe file extension from an image MIME type or URL path."""
    normalized = content_type.split(";")[0].strip().lower()
    if normalized in IMAGE_MIME_EXTENSIONS:
        return IMAGE_MIME_EXTENSIONS[normalized]
    path_lower = urlparse(fallback_url).path.lower()
    for ext in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"):
        if path_lower.endswith(ext):
            return ".jpg" if ext == ".jpeg" else ext
    return ".jpg"


async def download_image(image_url: str, max_bytes: int = MAX_IMAGE_BYTES) -> tuple[bytes, str, str]:
    """Download an image from a validated public URL and return (bytes, content_type, extension)."""
    validated_url = validate_public_url(image_url)

    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=15.0,
            headers={**DEFAULT_HEADERS, "Accept": "image/avif,image/webp,image/png,image/jpeg,image/*,*/*;q=0.8"},
        ) as client:
            response = await client.get(validated_url)
    except httpx.HTTPError as exc:
        raise ImageDownloadError(f"Failed to download image: {exc}") from exc

    validate_public_url(str(response.url))
    if response.status_code >= 400:
        raise ImageDownloadError(f"Image host returned HTTP {response.status_code}.")

    content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
    if not content_type.startswith("image/"):
        raise ImageDownloadError(f"URL did not return an image (content-type: {content_type or 'unknown'}).")

    content = response.content
    if not content:
        raise ImageDownloadError("Downloaded image is empty.")
    if len(content) > max_bytes:
        raise ImageDownloadError("Image exceeds the 10 MB size limit.")

    ext = extension_for_content_type(content_type, str(response.url))
    return content, content_type, ext
