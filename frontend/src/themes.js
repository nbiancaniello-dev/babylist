import { DEFAULT_LANGUAGE, tTheme } from "./i18n/translations";

export const BABY_THEMES = [
  {
    id: "sage",
    name: "Neutral Sage",
    vibe: "Earthy & serene botanicals",
    swatches: ["#f5f7f3", "#dbe8dc", "#5b8266"],
  },
  {
    id: "blossom",
    name: "Soft Blossom",
    vibe: "Warm blush & rose petals",
    swatches: ["#fdf6f7", "#fae1e6", "#c26b7f"],
  },
  {
    id: "sky",
    name: "Sky Blue",
    vibe: "Airy clouds & soft denim",
    swatches: ["#f4f8fc", "#dceaf8", "#4e7fa8"],
  },
  {
    id: "lemon",
    name: "Sunny Lemon",
    vibe: "Cheerful buttercream glow",
    swatches: ["#fdfaf0", "#faefc7", "#b5892e"],
  },
  {
    id: "lavender",
    name: "Lavender Dream",
    vibe: "Gentle twilight & lilac",
    swatches: ["#f8f5fc", "#e9def7", "#7d64a6"],
  },
];

export const ITEM_CATEGORIES = [
  "Essentials",
  "Nursery",
  "Clothing",
  "Feeding",
  "Bath & Care",
  "Travel & Gear",
  "Toys & Books",
];

export const PRIORITY_LABELS = {
  must_have: "Must-Have",
  medium: "Helpful",
  nice_to_have: "Nice to Have",
};

export const SEX_LABELS = {
  boy: "Baby Boy",
  girl: "Baby Girl",
  surprise: "Sweet Surprise",
};

export function getBabyThemes(language = DEFAULT_LANGUAGE) {
  return BABY_THEMES.map((theme) => {
    const localized = tTheme(theme.id, language);
    return {
      ...theme,
      name: localized.name || theme.name,
      vibe: localized.vibe || theme.vibe,
    };
  });
}
