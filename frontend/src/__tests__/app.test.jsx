import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { api, getStoredToken, resolveApiBase, setStoredToken } from "../api/client";
import {
  DEFAULT_LANGUAGE,
  SUPPORTED_LANGUAGES,
  createTranslator,
  formatDueDate,
  formatShortDate,
  interpolate,
  normalizeLanguage,
  tCategory,
  tPriority,
  tSex,
  tTheme,
  translate,
  translations,
} from "../i18n/translations";
import { BABY_THEMES, getBabyThemes } from "../themes";

const SHARE_ID = "leo-abc123";

const BASE_SETTINGS = {
  id: 1,
  share_id: SHARE_ID,
  baby_name: "Leo",
  baby_sex: "boy",
  theme: "sage",
  due_date: "2026-08-15",
  welcome_message: "We are thrilled to welcome Leo soon!",
  language: "en",
  storage_mode: "local",
  email_mode: "local",
  updated_at: "2026-06-01T12:00:00Z",
};

const SAMPLE_ITEMS = [
  {
    id: 1,
    title: "Organic Cotton Swaddle",
    url: "https://www.example.com/swaddle",
    image_url: "https://cdn.example.com/swaddle.jpg",
    image_storage_key: "items/swaddle.jpg",
    storage_backend: "local",
    price: "$34.00",
    category: "Essentials",
    priority: "must_have",
    notes: "Sage green preferred",
    is_reserved: false,
    reserved_by: null,
    reserved_note: null,
    reserved_at: null,
  },
  {
    id: 2,
    title: "Wooden Crib Mobile",
    url: "https://shop.example.org/mobile",
    image_url: null,
    image_storage_key: null,
    storage_backend: "none",
    price: "$48.00",
    category: "Nursery",
    priority: "nice_to_have",
    notes: "",
    is_reserved: true,
    reserved_by: "Aunt Maria",
    reserved_note: "Can't wait to meet Leo!",
    reserved_at: "2026-06-02T10:00:00Z",
  },
];

const SAMPLE_PARENTS = [
  {
    id: 1,
    email: "owner@example.com",
    role: "owner",
    created_at: "2026-05-01T10:00:00Z",
  },
  {
    id: 2,
    email: "coparent@example.com",
    role: "co_parent",
    created_at: "2026-05-02T10:00:00Z",
  },
];

function collectLeafKeys(obj, prefix = "") {
  return Object.entries(obj).flatMap(([key, value]) => {
    const path = prefix ? `${prefix}.${key}` : key;
    if (value && typeof value === "object" && !Array.isArray(value)) {
      return collectLeafKeys(value, path);
    }
    return [path];
  });
}

function createDeferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe("i18n translation dictionary & helpers", () => {
  it("has 100% key parity and non-empty strings between English and Spanish", () => {
    expect(SUPPORTED_LANGUAGES).toEqual(["en", "es"]);
    expect(DEFAULT_LANGUAGE).toBe("en");

    const enKeys = collectLeafKeys(translations.en).sort();
    const esKeys = collectLeafKeys(translations.es).sort();
    expect(esKeys).toEqual(enKeys);

    for (const key of enKeys) {
      expect(translate("en", key).trim().length).toBeGreaterThan(0);
      expect(translate("es", key).trim().length).toBeGreaterThan(0);
    }
  });

  it("supports interpolation, fallbacks, dates, and domain labels", () => {
    expect(normalizeLanguage("es")).toBe("es");
    expect(normalizeLanguage("fr")).toBe("en");

    expect(interpolate("Hello {name}!", { name: "Leo" })).toBe("Hello Leo!");
    expect(interpolate("Hello {name}!", {})).toBe("Hello {name}!");
    expect(translate("fr", "header.wishlist")).toBe("Wishlist");
    expect(translate("es", "nonexistent.key")).toBe("nonexistent.key");

    const esTranslator = createTranslator("es");
    expect(esTranslator.language).toBe("es");
    expect(esTranslator.t("app.pageTitle", { name: "Leo" })).toBe("Lista de bebé de Leo");

    expect(formatDueDate("", "es")).toBe("");
    expect(formatDueDate("not-a-date", "es")).toBe("not-a-date");
    expect(formatDueDate("2026-08-15", "en")).toMatch(/August/);
    expect(formatDueDate("2026-08-15", "es").toLowerCase()).toMatch(/agosto/);

    expect(formatShortDate("", "en")).toBe("");
    expect(formatShortDate("invalid", "en")).toBe("");
    expect(formatShortDate("2026-05-01T10:00:00Z", "es")).toBeTruthy();

    expect(tSex("boy", "en")).toBe("Baby Boy");
    expect(tSex("boy", "es")).toBe("Niño");
    expect(tSex("unknown", "es")).toBe("Dulce Sorpresa");

    expect(tPriority("must_have", "es")).toBe("Imprescindible");
    expect(tPriority("unknown", "es")).toBe("Lista");

    expect(tCategory("Nursery", "es")).toBe("Habitación del bebé");
    expect(tCategory("CustomCat", "es")).toBe("CustomCat");

    expect(tTheme("sage", "es")).toEqual({
      name: "Salvia Natural",
      vibe: "Botánicos serenos y terrosos",
    });
    expect(tTheme("unknown", "es")).toEqual({ name: "unknown", vibe: "" });

    const esThemes = getBabyThemes("es");
    expect(esThemes).toHaveLength(BABY_THEMES.length);
    expect(esThemes[0].id).toBe("sage");
    expect(esThemes[0].name).toBe("Salvia Natural");
  });
});

describe("api client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    setStoredToken("");
  });

  it("handles auth headers, JSON responses, 204 responses, and errors", async () => {
    setStoredToken("jwt-123");
    expect(getStoredToken()).toBe("jwt-123");

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        headers: { get: () => "application/json" },
        json: async () => BASE_SETTINGS,
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 204,
        headers: { get: () => "" },
      })
      .mockResolvedValueOnce({
        ok: false,
        status: 401,
        headers: { get: () => "application/json" },
        json: async () => ({ detail: "Invalid token" }),
      })
      .mockResolvedValueOnce({
        ok: false,
        status: 422,
        headers: { get: () => "application/json" },
        json: async () => ({ detail: [{ msg: "Field required" }] }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        headers: { get: () => "application/json" },
        json: async () => ({
          image_url: "/uploads/a.png",
          image_storage_key: "a.png",
          storage_backend: "local",
        }),
      });

    vi.stubGlobal("fetch", fetchMock);

    const s = await api.getSettings();
    expect(s.baby_name).toBe("Leo");
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBe("Bearer jwt-123");

    const deleted = await api.deleteItem(1);
    expect(deleted).toBeNull();
    expect(fetchMock.mock.calls[1][1].headers.Authorization).toBe("Bearer jwt-123");

    await expect(api.getMe()).rejects.toThrow("Invalid token");
    expect(getStoredToken()).toBe("");

    await expect(api.updateSettings({})).rejects.toThrow("Field required");

    expect(resolveApiBase({})).toBe("");
    expect(resolveApiBase({ VITE_API_BASE_URL: "https://api.example.com///" })).toBe(
      "https://api.example.com"
    );

    const file = new File(["abc"], "photo.png", { type: "image/png" });
    const uploaded = await api.uploadImage(file);
    expect(uploaded.storage_backend).toBe("local");
    expect(fetchMock.mock.calls[4][1].body).toBeInstanceOf(FormData);

    // Exercise remaining api methods
    setStoredToken("jwt-456");
    fetchMock.mockResolvedValue({
      ok: true,
      status: 200,
      headers: { get: () => "application/json" },
      json: async () => ({ ok: true }),
    });
    await api.getAuthStatus();
    await api.requestCode("a@b.com", "login");
    await api.verifyCode("a@b.com", "123456");
    await api.getParents();
    await api.addParent("b@c.com");
    await api.removeParent(2);
    await api.getItems();
    expect(fetchMock.mock.calls[11][1].headers.Authorization).toBe("Bearer jwt-456");
    await api.regenerateShareLink();
    expect(fetchMock.mock.calls[12][0]).toBe("/api/settings/regenerate-share-link");
    expect(fetchMock.mock.calls[12][1].headers.Authorization).toBe("Bearer jwt-456");
    await api.previewLink("https://example.com");
    await api.createItem({ title: "A", url: "https://example.com" });
    await api.updateItem(1, { title: "B" });
    await api.unreserveItem(1);
    await api.getPublicWishlist("leo-abc123");
    await api.reservePublicItem("leo-abc123", 1, { reserved_by: "Sam" });
    expect(fetchMock).toHaveBeenCalledTimes(19);
  });
});

describe("Baby Wishlist Multi-Family App & Translation Flows", () => {
  beforeEach(() => {
    window.history.pushState({}, "", "/");
    vi.restoreAllMocks();
    setStoredToken("");
  });

  function mockDefaultApi({ settings = BASE_SETTINGS, items = SAMPLE_ITEMS } = {}) {
    const publicSettings = {
      share_id: settings.share_id,
      baby_name: settings.baby_name,
      baby_sex: settings.baby_sex,
      theme: settings.theme,
      language: settings.language,
      due_date: settings.due_date,
      welcome_message: settings.welcome_message,
    };

    vi.spyOn(api, "getSettings").mockResolvedValue({ ...settings });
    vi.spyOn(api, "getItems").mockResolvedValue([...items]);
    vi.spyOn(api, "getPublicWishlist").mockResolvedValue({
      settings: publicSettings,
      items: [...items],
    });
    vi.spyOn(api, "getMe").mockResolvedValue({
      id: 1,
      email: "owner@example.com",
      role: "owner",
      baby_id: 1,
      share_id: settings.share_id,
    });
    vi.spyOn(api, "getParents").mockResolvedValue([...SAMPLE_PARENTS]);
    vi.spyOn(api, "getAuthStatus").mockResolvedValue({
      registration_open: true,
      email_mode: "local",
    });
  }

  it("renders unauthenticated Welcome Home Portal at / without fetching baby data and switches languages", async () => {
    const getSettingsSpy = vi.spyOn(api, "getSettings");
    const getItemsSpy = vi.spyOn(api, "getItems");

    const user = userEvent.setup();
    render(<App />);

    expect(
      await screen.findByText("A cozy, private wishlist for your baby's arrival")
    ).toBeInTheDocument();
    expect(getSettingsSpy).not.toHaveBeenCalled();
    expect(getItemsSpy).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "Wishlist" })).not.toBeInTheDocument();
    expect(document.head.querySelector('meta[name="robots"]')).toBeNull();
    expect(screen.getByRole("button", { name: "Create a Baby Wishlist" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Parent Sign In" })).toBeInTheDocument();

    // Clicking Parent Sign In opens /settings?mode=login
    vi.spyOn(api, "getAuthStatus").mockResolvedValue({
      registration_open: true,
      email_mode: "local",
    });
    await user.click(screen.getByRole("button", { name: "Parent Sign In" }));
    expect(window.location.pathname).toBe("/settings");
    expect(window.location.search).toBe("?mode=login");
    expect(await screen.findByRole("heading", { name: "Parent Sign In" })).toBeInTheDocument();

    // Navigate back to / and switch portal to Spanish
    await act(async () => {
      window.history.pushState({}, "", "/");
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    await user.click(screen.getByRole("button", { name: "ES" }));
    expect(
      await screen.findByText("Una lista privada y acogedora para la llegada de tu bebé")
    ).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("es");

    // Clicking Create a Baby Wishlist opens /settings?mode=register in Spanish
    await user.click(screen.getByRole("button", { name: "Crear una lista de bebé" }));
    expect(window.location.pathname).toBe("/settings");
    expect(window.location.search).toBe("?mode=register");
    expect(await screen.findByRole("heading", { name: "Crear lista de bebé" })).toBeInTheDocument();
  });

  it("redirects authenticated / to /b/:share_id and manages robots meta tag", async () => {
    setStoredToken("valid-token");
    mockDefaultApi();

    render(<App />);

    expect(await screen.findByText("Welcome, Leo!")).toBeInTheDocument();
    expect(window.location.pathname).toBe(`/b/${SHARE_ID}`);
    const robotsMeta = document.head.querySelector('meta[name="robots"]');
    expect(robotsMeta).not.toBeNull();
    expect(robotsMeta.getAttribute("content")).toBe("noindex, nofollow");
  });

  it("renders public /b/:share_id page, copies share link, filters items, and reserves a gift", async () => {
    mockDefaultApi();
    const reserveSpy = vi.spyOn(api, "reservePublicItem").mockResolvedValue({
      ...SAMPLE_ITEMS[0],
      is_reserved: true,
      reserved_by: "Uncle Sam",
      reserved_note: "Enjoy!",
    });

    window.history.pushState({}, "", `/b/${SHARE_ID}`);
    const user = userEvent.setup();
    const writeTextSpy = vi.spyOn(navigator.clipboard, "writeText");
    render(<App />);

    expect(await screen.findByText("Welcome, Leo!")).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("en");
    expect(document.title).toBe("Leo's Baby Wishlist");
    expect(screen.getByText("Baby Boy")).toBeInTheDocument();
    expect(screen.getByText("1 of 2 items reserved")).toBeInTheDocument();
    expect(screen.getByText("Organic Cotton Swaddle")).toBeInTheDocument();
    expect(screen.getByText("Wooden Crib Mobile")).toBeInTheDocument();
    expect(document.head.querySelector('meta[name="robots"]')?.getAttribute("content")).toBe(
      "noindex, nofollow"
    );

    // Copy Share Link
    await user.click(screen.getByRole("button", { name: "Copy shareable wishlist link" }));
    expect(writeTextSpy).toHaveBeenCalledWith(`${window.location.origin}/b/${SHARE_ID}`);
    expect(await screen.findByText("Link Copied!")).toBeInTheDocument();

    // Filter by Reserved
    await user.click(screen.getByRole("button", { name: "Reserved (1)" }));
    expect(screen.queryByText("Organic Cotton Swaddle")).not.toBeInTheDocument();
    expect(screen.getByText("Wooden Crib Mobile")).toBeInTheDocument();

    // Filter back to All and filter by Category
    await user.click(screen.getByRole("button", { name: "All (2)" }));
    await user.selectOptions(screen.getByLabelText("Filter by category"), "Essentials");
    expect(screen.getByText("Organic Cotton Swaddle")).toBeInTheDocument();
    expect(screen.queryByText("Wooden Crib Mobile")).not.toBeInTheDocument();

    // Search with no match -> empty filtered state
    await user.type(screen.getByPlaceholderText("Search items..."), "nonexistent");
    expect(screen.getByText("No items match your current filter")).toBeInTheDocument();
    await user.clear(screen.getByPlaceholderText("Search items..."));
    await user.selectOptions(screen.getByLabelText("Filter by category"), "all");

    // Reserve item via public endpoint
    await user.click(screen.getByRole("button", { name: "Reserve / Gift" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Your Name *"), "Uncle Sam");
    await user.type(screen.getByLabelText("Note for the Parents (optional)"), "Enjoy!");
    await user.click(screen.getByRole("button", { name: "Confirm Reservation" }));

    await waitFor(() => {
      expect(reserveSpy).toHaveBeenCalledWith(SHARE_ID, 1, {
        reserved_by: "Uncle Sam",
        reserved_note: "Enjoy!",
      });
    });
    expect(screen.getByText("Reserved by Uncle Sam")).toBeInTheDocument();
    expect(screen.getByText("2 of 2 items reserved")).toBeInTheDocument();

    // Leaving /b/:shareId removes <meta name="robots">
    await user.click(screen.getByRole("button", { name: "Parent Settings" }));
    expect(document.head.querySelector('meta[name="robots"]')).toBeNull();
  });

  it("renders public wishlist in Spanish and handles 404 wishlist not found", async () => {
    mockDefaultApi({
      settings: { ...BASE_SETTINGS, baby_name: "Luna", baby_sex: "girl", language: "es" },
      items: [],
    });

    window.history.pushState({}, "", `/b/${SHARE_ID}`);
    const { unmount } = render(<App />);

    expect(await screen.findByText("¡Bienvenida, Luna!")).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("es");
    expect(document.title).toBe("Lista de bebé de Luna");
    expect(screen.getByText("Niña")).toBeInTheDocument();
    expect(screen.getByText("0 de 0 artículos reservados")).toBeInTheDocument();
    unmount();

    const notFoundErr = new Error("Not found");
    notFoundErr.status = 404;
    vi.spyOn(api, "getPublicWishlist").mockRejectedValue(notFoundErr);

    window.history.pushState({}, "", "/b/missing-id");
    const user = userEvent.setup();
    render(<App />);

    expect(await screen.findByText("Wishlist not found")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Back to Home" }));
    expect(window.location.pathname).toBe("/");
    expect(
      await screen.findByText("A cozy, private wishlist for your baby's arrival")
    ).toBeInTheDocument();
  });

  it("handles parent registration/login toggle, status retry, back button, and verification", async () => {
    mockDefaultApi();
    vi.spyOn(api, "getAuthStatus")
      .mockRejectedValueOnce(new Error("Auth status unavailable"))
      .mockResolvedValue({
        registration_open: true,
        email_mode: "local",
      });
    const requestCodeSpy = vi.spyOn(api, "requestCode").mockResolvedValue({
      email: "mom@example.com",
      mode: "register",
      dev_code: "123456",
      email_mode: "local",
      expires_in_seconds: 600,
    });
    vi.spyOn(api, "verifyCode").mockResolvedValue({
      access_token: "token-abc",
      email: "mom@example.com",
      role: "owner",
      baby_id: 1,
      share_id: SHARE_ID,
    });

    window.history.pushState({}, "", "/settings");
    const user = userEvent.setup();
    render(<App />);

    expect(await screen.findByText("Auth status unavailable")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Try Again" }));

    expect(await screen.findByRole("heading", { name: "Parent Sign In" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Create Wishlist" }));
    expect(await screen.findByRole("heading", { name: "Create Baby Wishlist" })).toBeInTheDocument();

    await user.type(screen.getByLabelText("Parent Email Address"), "mom@example.com");
    await user.click(screen.getByRole("button", { name: "Create Wishlist & Send Code" }));
    expect(requestCodeSpy).toHaveBeenCalledWith("mom@example.com", "register");

    expect(await screen.findByText("Enter 6-Digit Code")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(await screen.findByRole("heading", { name: "Create Baby Wishlist" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Create Wishlist & Send Code" }));
    expect(await screen.findByText("Enter 6-Digit Code")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Fill code" }));
    await user.click(screen.getByRole("button", { name: "Resend Code" }));
    expect(
      await screen.findByText("A fresh 6-digit verification code has been issued.")
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Verify & Continue" }));
    expect(await screen.findByRole("heading", { name: "Parent Settings" })).toBeInTheDocument();
    expect(getStoredToken()).toBe("token-abc");

    // Verify browser popstate navigation to /b/:share_id
    await act(async () => {
      window.history.pushState({}, "", `/b/${SHARE_ID}`);
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(await screen.findByText("Welcome, Leo!")).toBeInTheDocument();
  });

  it("regenerates share link, switches language, preserves drafts, and navigates to public page", async () => {
    setStoredToken("valid-token");
    mockDefaultApi();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const regenerateSpy = vi.spyOn(api, "regenerateShareLink").mockResolvedValue({
      ...BASE_SETTINGS,
      share_id: "leo-new999",
    });
    const updateSpy = vi.spyOn(api, "updateSettings").mockImplementation(async (payload) => ({
      ...BASE_SETTINGS,
      share_id: "leo-new999",
      ...payload,
    }));

    window.history.pushState({}, "", "/settings");
    const user = userEvent.setup();
    const writeTextSpy = vi.spyOn(navigator.clipboard, "writeText");
    render(<App />);

    expect(await screen.findByRole("heading", { name: "Parent Settings" })).toBeInTheDocument();
    expect(screen.getByTestId("share-url-display")).toHaveTextContent(
      `${window.location.origin}/b/${SHARE_ID}`
    );

    // Copy Share Link from the Settings share card
    const copyButtons = screen.getAllByRole("button", { name: "Copy shareable wishlist link" });
    await user.click(copyButtons[copyButtons.length - 1]);
    expect(writeTextSpy).toHaveBeenCalledWith(`${window.location.origin}/b/${SHARE_ID}`);
    expect(await screen.findByText("Link Copied!")).toBeInTheDocument();

    // Regenerate Share Link
    await user.click(screen.getByRole("button", { name: "Regenerate Link" }));
    expect(regenerateSpy).toHaveBeenCalledTimes(1);
    expect(
      await screen.findByText(
        "New share link generated! Be sure to share the updated URL with friends and family."
      )
    ).toBeInTheDocument();
    expect(screen.getByTestId("share-url-display")).toHaveTextContent(
      `${window.location.origin}/b/leo-new999`
    );

    // Make unsaved draft edits before switching language
    const nameInput = screen.getByLabelText("Baby's Name *");
    await user.clear(nameInput);
    await user.type(nameInput, "Mateo");
    const welcomeInput = screen.getByLabelText("Welcome Message");
    await user.clear(welcomeInput);
    await user.type(welcomeInput, "Bienvenidos!");
    await user.click(screen.getByRole("button", { name: /Soft Blossom/i }));

    // Toggle language to Español
    const radioGroup = screen.getByRole("radiogroup", { name: /Language \/ Idioma/i });
    const spanishRadio = within(radioGroup).getByRole("radio", { name: "Español" });
    await user.click(spanishRadio);

    expect(await screen.findByRole("heading", { name: "Ajustes de Padres" })).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("es");
    expect(spanishRadio).toHaveAttribute("aria-checked", "true");

    // Unsaved drafts were NOT clobbered!
    expect(screen.getByLabelText("Nombre del bebé *")).toHaveValue("Mateo");
    expect(screen.getByLabelText("Mensaje de bienvenida")).toHaveValue("Bienvenidos!");
    expect(document.documentElement.dataset.theme).toBe("blossom");

    // Save Baby Settings with the edited draft + language: "es"
    await user.click(screen.getByRole("button", { name: "Guardar ajustes del bebé" }));
    expect(await screen.findByText("¡Perfil del bebé y tema guardados!")).toBeInTheDocument();
    expect(updateSpy).toHaveBeenLastCalledWith({
      baby_name: "Mateo",
      baby_sex: "boy",
      theme: "blossom",
      due_date: "2026-08-15",
      welcome_message: "Bienvenidos!",
      language: "es",
    });

    // Click View Public Page -> navigates to /b/leo-new999
    vi.spyOn(api, "getPublicWishlist").mockResolvedValueOnce({
      settings: {
        share_id: "leo-new999",
        baby_name: "Mateo",
        baby_sex: "boy",
        theme: "blossom",
        language: "es",
        due_date: "2026-08-15",
        welcome_message: "Bienvenidos!",
      },
      items: SAMPLE_ITEMS,
    });
    await user.click(screen.getByRole("button", { name: "Ver página pública" }));
    expect(window.location.pathname).toBe("/b/leo-new999");
    expect(await screen.findByText("¡Bienvenido, Mateo!")).toBeInTheDocument();
  });

  it("handles concurrent language toggles (latest wins) and reverts with inline error on failure", async () => {
    setStoredToken("valid-token");
    mockDefaultApi();

    const req1 = createDeferred();
    const req2 = createDeferred();
    const updateSpy = vi
      .spyOn(api, "updateSettings")
      .mockReturnValueOnce(req1.promise)
      .mockReturnValueOnce(req2.promise)
      .mockRejectedValueOnce(new Error("Server error saving language"));

    window.history.pushState({}, "", "/settings");
    const user = userEvent.setup();
    render(<App />);

    expect(await screen.findByRole("heading", { name: "Parent Settings" })).toBeInTheDocument();
    const spanishBtn = screen.getByRole("radio", { name: "Español" });
    const englishBtn = screen.getByRole("radio", { name: "English" });

    await user.click(spanishBtn);
    expect(document.documentElement.lang).toBe("es");
    await user.click(englishBtn);
    expect(document.documentElement.lang).toBe("en");

    await act(async () => {
      req2.resolve({ ...BASE_SETTINGS, language: "en" });
    });
    await act(async () => {
      req1.reject(new Error("Stale failure should be ignored"));
    });

    expect(document.documentElement.lang).toBe("en");
    expect(screen.queryByText("Stale failure should be ignored")).not.toBeInTheDocument();

    await user.click(spanishBtn);
    expect(await screen.findByText("Server error saving language")).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("en");
    expect(englishBtn).toHaveAttribute("aria-checked", "true");
    expect(updateSpy).toHaveBeenCalledTimes(3);
  });

  it("manages items (AddItemForm, preview, upload, unreserve, delete) and co-parents", async () => {
    setStoredToken("valid-token");
    mockDefaultApi();
    vi.spyOn(window, "confirm").mockReturnValue(true);

    vi.spyOn(api, "previewLink").mockResolvedValue({
      url: "https://store.example.com/stroller",
      title: "Travel Stroller",
      price: "$199.00",
      image_url: "https://store.example.com/stroller.jpg",
      description: "Lightweight fold",
      warning: "Price estimated",
    });
    vi.spyOn(api, "uploadImage").mockResolvedValue({
      image_url: "/uploads/stroller.jpg",
      image_storage_key: "stroller.jpg",
      storage_backend: "s3",
    });
    vi.spyOn(api, "createItem").mockResolvedValue({
      id: 3,
      title: "Travel Stroller",
      url: "https://store.example.com/stroller",
      image_url: "/uploads/stroller.jpg",
      image_storage_key: "stroller.jpg",
      storage_backend: "s3",
      price: "$199.00",
      category: "Travel & Gear",
      priority: "must_have",
      notes: "Lightweight fold",
      is_reserved: false,
    });
    vi.spyOn(api, "unreserveItem").mockResolvedValue({
      ...SAMPLE_ITEMS[1],
      is_reserved: false,
      reserved_by: null,
      reserved_note: null,
    });
    vi.spyOn(api, "deleteItem").mockResolvedValue(null);
    vi.spyOn(api, "addParent").mockResolvedValue({
      id: 3,
      email: "third@example.com",
      role: "co_parent",
      created_at: "2026-06-05T10:00:00Z",
    });
    vi.spyOn(api, "removeParent").mockResolvedValue(null);

    window.history.pushState({}, "", "/settings");
    const user = userEvent.setup();
    render(<App />);

    await user.click(await screen.findByRole("tab", { name: /Manage Items/i }));
    expect(screen.getByText("Add Wishlist Item")).toBeInTheDocument();

    await user.type(
      screen.getByLabelText("Article / Product Link *"),
      "https://store.example.com/stroller"
    );
    await user.click(screen.getByRole("button", { name: "Fetch Details" }));
    expect(await screen.findByText("Price estimated")).toBeInTheDocument();
    expect(screen.getByLabelText("Item Title *")).toHaveValue("Travel Stroller");

    const fileInput = document.getElementById("item-image-file");
    const file = new File(["img"], "stroller.jpg", { type: "image/jpeg" });
    fireEvent.change(fileInput, { target: { files: [file] } });
    expect(await screen.findByText("Uploaded image ready (s3)")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Category"), "Travel & Gear");
    await user.selectOptions(screen.getByLabelText("Priority"), "must_have");
    const priceInput = screen.getByLabelText("Price (optional)");
    await user.clear(priceInput);
    await user.type(priceInput, "$189.00");
    const notesInput = screen.getByLabelText("Notes (size, color preference, etc.)");
    await user.clear(notesInput);
    await user.type(notesInput, "Charcoal gray");
    await user.click(screen.getByRole("button", { name: "Add to Wishlist" }));
    expect(
      await screen.findByText("Item added and product image saved to AWS S3!")
    ).toBeInTheDocument();
    expect(screen.getByText("Travel Stroller")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Unreserve" }));
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "Unreserve" })).not.toBeInTheDocument();
    });

    const deleteButtons = screen.getAllByRole("button", { name: "Delete" });
    await user.click(deleteButtons[0]);
    await waitFor(() => {
      expect(screen.queryByText("Travel Stroller")).not.toBeInTheDocument();
    });

    await user.click(screen.getByRole("tab", { name: /Parents & Access/i }));
    expect(await screen.findByText("owner@example.com")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Co-parent email address"), "third@example.com");
    await user.click(screen.getByRole("button", { name: "Add Co-Parent" }));
    expect(
      await screen.findByText(/Invited third@example.com as a co-parent/)
    ).toBeInTheDocument();

    const removeButtons = screen.getAllByRole("button", { name: "Remove" });
    expect(removeButtons[0]).toBeDisabled();
    await user.click(removeButtons[1]);
    expect(
      await screen.findByText("Removed access for coparent@example.com.")
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("button", { name: "Create a Baby Wishlist" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/");
    expect(getStoredToken()).toBe("");
  });

  it("renders Gmail / SMTP delivery status in LoginForm and SettingsPage", async () => {
    mockDefaultApi({
      settings: { ...BASE_SETTINGS, email_mode: "smtp" },
    });
    vi.spyOn(api, "getAuthStatus").mockResolvedValue({
      registration_open: true,
      email_mode: "smtp",
    });
    vi.spyOn(api, "requestCode").mockResolvedValue({
      email: "owner@example.com",
      mode: "login",
      dev_code: null,
      email_mode: "smtp",
      expires_in_seconds: 600,
    });
    vi.spyOn(api, "verifyCode").mockResolvedValue({
      access_token: "smtp-token",
      email: "owner@example.com",
      role: "owner",
      baby_id: 1,
      share_id: SHARE_ID,
    });

    window.history.pushState({}, "", "/settings");
    const user = userEvent.setup();
    render(<App />);

    expect(await screen.findByRole("heading", { name: "Parent Sign In" })).toBeInTheDocument();
    expect(screen.queryByText(/Email delivery:/)).not.toBeInTheDocument();
    expect(screen.queryByText("Gmail / SMTP")).not.toBeInTheDocument();

    await user.type(screen.getByLabelText("Parent Email Address"), "owner@example.com");
    await user.click(screen.getByRole("button", { name: "Send 6-Digit Code" }));

    expect(await screen.findByText("Enter 6-Digit Code")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Fill code" })).not.toBeInTheDocument();
    expect(screen.queryByText(/Email delivery:/)).not.toBeInTheDocument();
    expect(screen.queryByText("Gmail / SMTP")).not.toBeInTheDocument();

    await user.type(screen.getByLabelText("6-Digit Verification Code"), "123456");
    await user.click(screen.getByRole("button", { name: "Verify & Continue" }));

    expect(await screen.findByRole("heading", { name: "Parent Settings" })).toBeInTheDocument();
    expect(screen.queryByText("Gmail / SMTP Email Active")).not.toBeInTheDocument();
    expect(screen.queryByText(/Image Storage:/)).not.toBeInTheDocument();
  });
});
