import { createContext, createElement, useContext } from "react";

export const SUPPORTED_LANGUAGES = ["en", "es"];
export const DEFAULT_LANGUAGE = "en";

export const LANGUAGE_OPTIONS = [
  { id: "en", label: "English" },
  { id: "es", label: "Español" },
];

export const translations = {
  en: {
    app: {
      pageTitle: "{name}'s Baby Wishlist",
      portalPageTitle: "Babylist — Private Family Baby Wishlists",
      loadError: "Could not load wishlist data.",
      loadingWishlist: "Loading {name}'s wishlist...",
      filterByStatusAria: "Filter by status",
      filterAll: "All ({count})",
      filterAvailable: "Available ({count})",
      filterReserved: "Reserved ({count})",
      filterByCategoryAria: "Filter by category",
      allCategories: "All Categories",
      searchPlaceholder: "Search items...",
      emptyWishlistTitle: "The wishlist is empty right now",
      emptyWishlistBody: "Parents can sign in under Parent Settings to add the first baby items.",
      emptyFilteredTitle: "No items match your current filter",
      emptyFilteredBody: "Try clearing the search box or switching categories.",
      footer: "Made with love for {name} · Share this page with friends & family",
      portalFooter: "Babylist · Private, shareable baby wishlists for growing families",
    },
    header: {
      brandTitle: "{name}'s Wishlist",
      portalBrandTitle: "Babylist",
      navAria: "Main navigation",
      wishlist: "Wishlist",
      parentSettings: "Parent Settings",
      signOut: "Sign out",
    },
    share: {
      shareLink: "Share Link",
      linkCopied: "Link Copied!",
      copyAria: "Copy shareable wishlist link",
    },
    portal: {
      badge: "Private Family Wishlists",
      languageSwitcherAria: "Switch language",
      title: "A cozy, private wishlist for your baby's arrival",
      subtitle:
        "Create your own personalized baby registry with a private shareable link for friends and family—no ads, no public directories.",
      createCta: "Create a Baby Wishlist",
      signInCta: "Parent Sign In",
      feature1Title: "Private Shareable Link",
      feature1Body:
        "Each family receives an unlisted /b/... link to share with loved ones—and you can regenerate it anytime.",
      feature2Title: "Easy Links & Gift Reservations",
      feature2Body:
        "Paste any store link to fetch product details and save images, while guests reserve gifts with no duplicates.",
      feature3Title: "Themes, Bilingual & Co-Parents",
      feature3Body:
        "Choose from 5 pastel nursery themes, switch between English and Español, and invite a co-parent in seconds.",
    },
    publicWishlist: {
      notFoundTitle: "Wishlist not found",
      notFoundBody:
        "This share link may be incorrect, or the parents may have generated a new private link.",
      backHome: "Back to Home",
    },
    hero: {
      expectedDate: "Expected {date}",
      welcomeTitle: "Welcome, {name}!",
      welcomeTitleBoy: "Welcome, {name}!",
      welcomeTitleGirl: "Welcome, {name}!",
      giftingProgress: "Gifting Progress",
      progressSingle: "{reserved} of {total} item reserved",
      progressPlural: "{reserved} of {total} items reserved",
      progressAria: "Wishlist gifting progress",
    },
    itemCard: {
      noPreviewImage: "No preview image",
      wishlistFallback: "Wishlist",
      reserved: "Reserved",
      storeFallback: "store",
      reservedBy: "Reserved by {name}",
      viewStore: "View Store",
      reserveGift: "Reserve / Gift",
    },
    reserveModal: {
      title: "Reserve Gift",
      closeAria: "Close",
      descriptionBefore: "Mark ",
      descriptionAfter: " as reserved so others don't buy a duplicate.",
      nameRequiredError: "Please enter your name so the parents know who is gifting this.",
      reserveError: "Could not reserve this item.",
      yourNameLabel: "Your Name *",
      yourNamePlaceholder: "e.g., Aunt Clara & Uncle Sam",
      noteLabel: "Note for the Parents (optional)",
      notePlaceholder: "Wishing you both the happiest arrival!",
      cancel: "Cancel",
      reserving: "Reserving...",
      confirm: "Confirm Reservation",
    },
    login: {
      checkingAccess: "Checking parent access...",
      preparingSignIn: "Preparing passwordless sign-in.",
      statusError: "Could not check parent account status.",
      tryAgain: "Try Again",
      modeToggleAria: "Choose account action",
      tabRegister: "Create Wishlist",
      tabSignIn: "Parent Sign In",
      verifyTitle: "Enter 6-Digit Code",
      registerTitle: "Create Baby Wishlist",
      signInTitle: "Parent Sign In",
      verifySubtitle: "Sent to {email} (valid for {minutes} min)",
      registerSubtitle:
        "Create a new private baby wishlist for your family with your email address.",
      signInSubtitle: "Passwordless sign-in with a one-time 6-digit email code.",
      multiFamilyBanner:
        "Each registration creates a separate, private baby wishlist with its own shareable link. You can invite a co-parent anytime after signing in.",
      registrationClosed:
        "New wishlist registration is currently closed. Please sign in with an invited parent email.",
      emailLabel: "Parent Email Address",
      emailPlaceholder: "parent@example.com",
      sendingCode: "Sending code...",
      registerAndSend: "Create Wishlist & Send Code",
      sendCode: "Send 6-Digit Code",
      requestCodeError: "Could not send verification code.",
      resendSuccess: "A fresh 6-digit verification code has been issued.",
      resendError: "Could not resend verification code.",
      invalidCodeError: "Please enter the 6-digit verification code.",
      verifyError: "Verification failed. Please check the code and try again.",
      devBannerLabel: "Local Dev Mode (no AWS SES)",
      devBannerCodePrefix: "Your 6-digit code is ",
      fillCode: "Fill code",
      otpLabel: "6-Digit Verification Code",
      otpPlaceholder: "000000",
      verifying: "Verifying...",
      verifyAndContinue: "Verify & Continue",
      back: "Back",
      sending: "Sending...",
      resendCode: "Resend Code",
    },
    addItem: {
      heading: "Add Wishlist Item",
      subtitleS3: "Paste a product link to validate it and fetch its image (saved to AWS S3).",
      subtitleLocal:
        "Paste a product link to validate it and fetch its image (saved to local uploads/ until AWS keys are added).",
      pasteUrlFirst: "Paste a product link first.",
      validateUrlError: "Could not validate URL.",
      uploadError: "Image upload failed.",
      createError: "Could not add item.",
      addedS3: "Item added and product image saved to AWS S3!",
      addedLocal: "Item added and product image saved to local storage!",
      addedNone: "Item added to the wishlist!",
      urlLabel: "Article / Product Link *",
      urlPlaceholder: "https://www.store.com/product/...",
      checking: "Checking...",
      fetchDetails: "Fetch Details",
      previewAlt: "Item preview",
      readyToCustomize: "Ready to customize",
      uploadedImageReady: "Uploaded image ready ({backend})",
      imageUrlDetected: "Image URL detected — will be downloaded & stored when you click Add Item",
      noImageFoundYet: "No image found yet — paste an Image URL or upload a photo below",
      titleLabel: "Item Title *",
      titlePlaceholder: "e.g., Organic Cotton Swaddle Set",
      priceLabel: "Price (optional)",
      pricePlaceholder: "$39.99",
      categoryLabel: "Category",
      priorityLabel: "Priority",
      imageUrlLabel: "Image URL (auto-filled or manual)",
      imageUrlPlaceholder: "https://...",
      uploadLabel: "Or Upload Image Directly",
      uploading: "Uploading...",
      chooseImage: "Choose image file",
      notesLabel: "Notes (size, color preference, etc.)",
      notesPlaceholder: "Color: Sage green or natural wood",
      saving: "Saving item...",
      submit: "Add to Wishlist",
    },
    settings: {
      title: "Parent Settings",
      subtitle:
        "Personalize your baby's landing page, manage wishlist items, and control parent access.",
      tabBabyTheme: "Baby & Theme",
      tabManageItems: "Manage Items ({count})",
      tabParentsAccess: "Parents & Access",
      saveSuccess: "Baby profile & theme saved!",
      saveError: "Failed to update settings.",
      languageSaveError: "Failed to update language.",
      shareCardTitle: "Share Your Baby's Wishlist",
      shareCardSubtitle:
        "Friends and family with this private link can view your wishlist and reserve gifts. Search engines are instructed not to index this page.",
      shareUrlLabel: "Private Share URL",
      viewPublicPage: "View Public Page",
      regenerateLink: "Regenerate Link",
      regeneratingLink: "Regenerating...",
      confirmRegenerateLink:
        "Generate a new shareable link? The old link will stop working immediately and anyone with the old link will no longer be able to view your wishlist.",
      regenerateSuccess:
        "New share link generated! Be sure to share the updated URL with friends and family.",
      regenerateError: "Could not regenerate share link.",
      babyNameLabel: "Baby's Name *",
      babyNamePlaceholder: "e.g., Baby Oliver or Little Bean",
      dueDateLabel: "Expected Due Date (optional)",
      babySexLabel: "Baby's Sex",
      languageLabel: "Language / Idioma",
      welcomeMessageLabel: "Welcome Message",
      themeLabel: "Baby Theme (live preview)",
      saving: "Saving...",
      saveButton: "Save Baby Settings",
      emptyItemsTitle: "No items on your wishlist yet",
      emptyItemsBody: "Paste a link above to add your first baby essential.",
      itemImageIn: "Image in {backend}",
      itemReservedBy: "Reserved by {name}",
      unreserve: "Unreserve",
      delete: "Delete",
      unreserveError: "Could not unreserve item.",
      confirmDeleteItem: 'Remove "{title}" from the wishlist?',
      deleteError: "Could not delete item.",
      inviteTitle: "Invite Co-Parent",
      inviteSubtitle:
        "Invited co-parents can immediately sign in using their own 6-digit email code.",
      inviteEmailAria: "Co-parent email address",
      inviteEmailPlaceholder: "coparent@example.com",
      addingParent: "Adding...",
      addCoParent: "Add Co-Parent",
      inviteSuccess:
        "Invited {email} as a co-parent. They can immediately sign in with a 6-digit email code.",
      inviteError: "Could not add co-parent.",
      registeredParentsTitle: "Registered Parents",
      parentCountOne: "{count} parent",
      parentCountMany: "{count} parents",
      loadingParents: "Loading registered parents...",
      loadParentsError: "Failed to load registered parents.",
      noParentsTitle: "No parents listed",
      noParentsBody: "Add a co-parent email above to share management access.",
      roleOwner: "Owner",
      roleCoParent: "Co-Parent",
      roleYou: "You",
      addedDate: "Added {date}",
      tooltipOwner: "The primary owner account cannot be removed",
      tooltipNotOwner: "Only the primary owner can remove co-parents",
      tooltipSelf: "You cannot remove your own active account",
      tooltipOnlyParent: "At least one parent account must remain",
      tooltipRemoveEmail: "Remove {email}",
      removingParent: "Removing...",
      removeParent: "Remove",
      confirmRemoveParent: 'Remove parent access for "{email}"?',
      removeParentSuccess: "Removed access for {email}.",
      removeParentError: "Could not remove parent.",
    },
    sex: {
      boy: "Baby Boy",
      girl: "Baby Girl",
      surprise: "Sweet Surprise",
    },
    priority: {
      must_have: "Must-Have",
      medium: "Helpful",
      nice_to_have: "Nice to Have",
    },
    categories: {
      Essentials: "Essentials",
      Nursery: "Nursery",
      Clothing: "Clothing",
      Feeding: "Feeding",
      "Bath & Care": "Bath & Care",
      "Travel & Gear": "Travel & Gear",
      "Toys & Books": "Toys & Books",
    },
    themes: {
      sage: {
        name: "Neutral Sage",
        vibe: "Earthy & serene botanicals",
      },
      blossom: {
        name: "Soft Blossom",
        vibe: "Warm blush & rose petals",
      },
      sky: {
        name: "Sky Blue",
        vibe: "Airy clouds & soft denim",
      },
      lemon: {
        name: "Sunny Lemon",
        vibe: "Cheerful buttercream glow",
      },
      lavender: {
        name: "Lavender Dream",
        vibe: "Gentle twilight & lilac",
      },
    },
  },
  es: {
    app: {
      pageTitle: "Lista de bebé de {name}",
      portalPageTitle: "Babylist — Listas privadas para bebés",
      loadError: "No se pudieron cargar los datos de la lista.",
      loadingWishlist: "Cargando la lista de {name}...",
      filterByStatusAria: "Filtrar por estado",
      filterAll: "Todos ({count})",
      filterAvailable: "Disponibles ({count})",
      filterReserved: "Reservados ({count})",
      filterByCategoryAria: "Filtrar por categoría",
      allCategories: "Todas las categorías",
      searchPlaceholder: "Buscar artículos...",
      emptyWishlistTitle: "La lista de deseos está vacía por ahora",
      emptyWishlistBody:
        "Los padres pueden iniciar sesión en Ajustes de Padres para añadir los primeros artículos del bebé.",
      emptyFilteredTitle: "Ningún artículo coincide con el filtro actual",
      emptyFilteredBody: "Prueba borrando la búsqueda o cambiando de categoría.",
      footer: "Hecho con amor para {name} · Comparte esta página con amigos y familiares",
      portalFooter: "Babylist · Listas de bebé privadas y compartibles para familias",
    },
    header: {
      brandTitle: "Lista de {name}",
      portalBrandTitle: "Babylist",
      navAria: "Navegación principal",
      wishlist: "Lista",
      parentSettings: "Ajustes de Padres",
      signOut: "Cerrar sesión",
    },
    share: {
      shareLink: "Compartir enlace",
      linkCopied: "¡Enlace copiado!",
      copyAria: "Copiar enlace compartible de la lista",
    },
    portal: {
      badge: "Listas privadas por familia",
      languageSwitcherAria: "Cambiar idioma",
      title: "Una lista privada y acogedora para la llegada de tu bebé",
      subtitle:
        "Crea tu propia lista personalizada con un enlace privado para compartir con amigos y familiares, sin anuncios ni directorios públicos.",
      createCta: "Crear una lista de bebé",
      signInCta: "Acceso de padres",
      feature1Title: "Enlace privado compartible",
      feature1Body:
        "Cada familia recibe un enlace privado /b/... para compartir con sus seres queridos y puede regenerarlo cuando quiera.",
      feature2Title: "Enlaces fáciles y reservas",
      feature2Body:
        "Pega cualquier enlace de tienda para obtener detalles e imágenes, mientras los invitados reservan regalos sin duplicados.",
      feature3Title: "Temas, bilingüe y co-padres",
      feature3Body:
        "Elige entre 5 temas pastel, cambia entre inglés y español e invita a otro padre o madre en segundos.",
    },
    publicWishlist: {
      notFoundTitle: "Lista no encontrada",
      notFoundBody:
        "Es posible que este enlace sea incorrecto o que los padres hayan generado un nuevo enlace privado.",
      backHome: "Volver al inicio",
    },
    hero: {
      expectedDate: "Fecha prevista: {date}",
      welcomeTitle: "¡Bienvenido/a, {name}!",
      welcomeTitleBoy: "¡Bienvenido, {name}!",
      welcomeTitleGirl: "¡Bienvenida, {name}!",
      giftingProgress: "Progreso de regalos",
      progressSingle: "{reserved} de {total} artículo reservado",
      progressPlural: "{reserved} de {total} artículos reservados",
      progressAria: "Progreso de regalos de la lista",
    },
    itemCard: {
      noPreviewImage: "Sin imagen previa",
      wishlistFallback: "Lista",
      reserved: "Reservado",
      storeFallback: "tienda",
      reservedBy: "Reservado por {name}",
      viewStore: "Ver tienda",
      reserveGift: "Reservar / Regalar",
    },
    reserveModal: {
      title: "Reservar regalo",
      closeAria: "Cerrar",
      descriptionBefore: "Marca ",
      descriptionAfter: " como reservado para que nadie compre un duplicado.",
      nameRequiredError:
        "Por favor, escribe tu nombre para que los padres sepan quién hace el regalo.",
      reserveError: "No se pudo reservar este artículo.",
      yourNameLabel: "Tu nombre *",
      yourNamePlaceholder: "ej., Tía Clara y Tío Sam",
      noteLabel: "Nota para los padres (opcional)",
      notePlaceholder: "¡Les deseamos la llegada más feliz!",
      cancel: "Cancelar",
      reserving: "Reservando...",
      confirm: "Confirmar reserva",
    },
    login: {
      checkingAccess: "Verificando acceso de padres...",
      preparingSignIn: "Preparando inicio de sesión sin contraseña.",
      statusError: "No se pudo verificar el estado de la cuenta de padres.",
      tryAgain: "Intentar de nuevo",
      modeToggleAria: "Elegir acción de cuenta",
      tabRegister: "Crear lista",
      tabSignIn: "Acceso de padres",
      verifyTitle: "Ingresa el código de 6 dígitos",
      registerTitle: "Crear lista de bebé",
      signInTitle: "Acceso de padres",
      verifySubtitle: "Enviado a {email} (válido por {minutes} min)",
      registerSubtitle: "Crea una nueva lista privada para tu bebé con tu correo electrónico.",
      signInSubtitle: "Inicio de sesión sin contraseña con un código de 6 dígitos por correo.",
      multiFamilyBanner:
        "Cada registro crea una lista privada independiente para tu bebé con su propio enlace compartible. Podrás invitar a otro padre o madre en cualquier momento.",
      registrationClosed:
        "El registro de nuevas listas está cerrado por ahora. Inicia sesión con un correo de padre/madre invitado.",
      emailLabel: "Correo electrónico del padre o madre",
      emailPlaceholder: "padres@ejemplo.com",
      sendingCode: "Enviando código...",
      registerAndSend: "Crear lista y enviar código",
      sendCode: "Enviar código de 6 dígitos",
      requestCodeError: "No se pudo enviar el código de verificación.",
      resendSuccess: "Se ha emitido un nuevo código de verificación de 6 dígitos.",
      resendError: "No se pudo reenviar el código de verificación.",
      invalidCodeError: "Por favor, ingresa el código de verificación de 6 dígitos.",
      verifyError: "Error de verificación. Revisa el código e inténtalo de nuevo.",
      devBannerLabel: "Modo desarrollo local (sin AWS SES)",
      devBannerCodePrefix: "Tu código de 6 dígitos es ",
      fillCode: "Rellenar código",
      otpLabel: "Código de verificación de 6 dígitos",
      otpPlaceholder: "000000",
      verifying: "Verificando...",
      verifyAndContinue: "Verificar y continuar",
      back: "Volver",
      sending: "Enviando...",
      resendCode: "Reenviar código",
    },
    addItem: {
      heading: "Añadir artículo a la lista",
      subtitleS3: "Pega un enlace del producto para validarlo y obtener su imagen (se guarda en AWS S3).",
      subtitleLocal:
        "Pega un enlace del producto para validarlo y obtener su imagen (se guarda en uploads/ local hasta configurar AWS).",
      pasteUrlFirst: "Pega primero un enlace del producto.",
      validateUrlError: "No se pudo validar la URL.",
      uploadError: "Error al subir la imagen.",
      createError: "No se pudo añadir el artículo.",
      addedS3: "¡Artículo añadido e imagen guardada en AWS S3!",
      addedLocal: "¡Artículo añadido e imagen guardada en almacenamiento local!",
      addedNone: "¡Artículo añadido a la lista!",
      urlLabel: "Enlace del artículo / producto *",
      urlPlaceholder: "https://www.tienda.com/producto/...",
      checking: "Comprobando...",
      fetchDetails: "Obtener detalles",
      previewAlt: "Vista previa del artículo",
      readyToCustomize: "Listo para personalizar",
      uploadedImageReady: "Imagen subida lista ({backend})",
      imageUrlDetected:
        "URL de imagen detectada — se descargará y guardará al pulsar Añadir a la lista",
      noImageFoundYet:
        "Aún no se encontró imagen — pega una URL de imagen o sube una foto abajo",
      titleLabel: "Nombre del artículo *",
      titlePlaceholder: "ej., Set de arrullos de algodón orgánico",
      priceLabel: "Precio (opcional)",
      pricePlaceholder: "$39.99",
      categoryLabel: "Categoría",
      priorityLabel: "Prioridad",
      imageUrlLabel: "URL de la imagen (automática o manual)",
      imageUrlPlaceholder: "https://...",
      uploadLabel: "O subir imagen directamente",
      uploading: "Subiendo...",
      chooseImage: "Elegir archivo de imagen",
      notesLabel: "Notas (talla, preferencia de color, etc.)",
      notesPlaceholder: "Color: verde salvia o madera natural",
      saving: "Guardando artículo...",
      submit: "Añadir a la lista",
    },
    settings: {
      title: "Ajustes de Padres",
      subtitle:
        "Personaliza la página de tu bebé, gestiona los artículos de la lista y controla el acceso de los padres.",
      tabBabyTheme: "Bebé y tema",
      tabManageItems: "Gestionar artículos ({count})",
      tabParentsAccess: "Padres y acceso",
      saveSuccess: "¡Perfil del bebé y tema guardados!",
      saveError: "No se pudieron actualizar los ajustes.",
      languageSaveError: "No se pudo actualizar el idioma.",
      shareCardTitle: "Comparte la lista de tu bebé",
      shareCardSubtitle:
        "Amigos y familiares con este enlace privado pueden ver tu lista y reservar regalos. Se indica a los buscadores que no indexen esta página.",
      shareUrlLabel: "Enlace privado para compartir",
      viewPublicPage: "Ver página pública",
      regenerateLink: "Regenerar enlace",
      regeneratingLink: "Regenerando...",
      confirmRegenerateLink:
        "¿Generar un nuevo enlace compartible? El enlace anterior dejará de funcionar de inmediato y nadie que lo tenga podrá acceder a la lista.",
      regenerateSuccess:
        "¡Nuevo enlace generado! Recuerda compartir la URL actualizada con amigos y familiares.",
      regenerateError: "No se pudo regenerar el enlace para compartir.",
      babyNameLabel: "Nombre del bebé *",
      babyNamePlaceholder: "ej., Bebé Mateo o Pequeño Frijol",
      dueDateLabel: "Fecha prevista de parto (opcional)",
      babySexLabel: "Sexo del bebé",
      languageLabel: "Idioma / Language",
      welcomeMessageLabel: "Mensaje de bienvenida",
      themeLabel: "Tema del bebé (vista previa)",
      saving: "Guardando...",
      saveButton: "Guardar ajustes del bebé",
      emptyItemsTitle: "Aún no hay artículos en tu lista",
      emptyItemsBody: "Pega un enlace arriba para añadir el primer artículo esencial.",
      itemImageIn: "Imagen en {backend}",
      itemReservedBy: "Reservado por {name}",
      unreserve: "Quitar reserva",
      delete: "Eliminar",
      unreserveError: "No se pudo quitar la reserva del artículo.",
      confirmDeleteItem: '¿Eliminar "{title}" de la lista de deseos?',
      deleteError: "No se pudo eliminar el artículo.",
      inviteTitle: "Invitar a otro padre/madre",
      inviteSubtitle:
        "Los padres invitados pueden iniciar sesión de inmediato con su propio código de 6 dígitos por correo.",
      inviteEmailAria: "Correo electrónico del otro padre/madre",
      inviteEmailPlaceholder: "copadre@ejemplo.com",
      addingParent: "Añadiendo...",
      addCoParent: "Añadir padre/madre",
      inviteSuccess:
        "Se invitó a {email}. Ya puede iniciar sesión con un código de 6 dígitos por correo.",
      inviteError: "No se pudo añadir al padre/madre.",
      registeredParentsTitle: "Padres registrados",
      parentCountOne: "{count} padre/madre",
      parentCountMany: "{count} padres",
      loadingParents: "Cargando padres registrados...",
      loadParentsError: "No se pudieron cargar los padres registrados.",
      noParentsTitle: "No hay padres registrados",
      noParentsBody: "Añade arriba el correo de otro padre o madre para compartir la gestión.",
      roleOwner: "Propietario",
      roleCoParent: "Co-padre",
      roleYou: "Tú",
      addedDate: "Añadido el {date}",
      tooltipOwner: "No se puede eliminar la cuenta del propietario principal",
      tooltipNotOwner: "Solo el propietario principal puede eliminar co-padres",
      tooltipSelf: "No puedes eliminar tu propia cuenta activa",
      tooltipOnlyParent: "Debe permanecer al menos una cuenta de padre o madre",
      tooltipRemoveEmail: "Eliminar a {email}",
      removingParent: "Eliminando...",
      removeParent: "Eliminar",
      confirmRemoveParent: '¿Eliminar el acceso de "{email}"?',
      removeParentSuccess: "Se eliminó el acceso de {email}.",
      removeParentError: "No se pudo eliminar al padre/madre.",
    },
    sex: {
      boy: "Niño",
      girl: "Niña",
      surprise: "Dulce Sorpresa",
    },
    priority: {
      must_have: "Imprescindible",
      medium: "Útil",
      nice_to_have: "Opcional",
    },
    categories: {
      Essentials: "Esenciales",
      Nursery: "Habitación del bebé",
      Clothing: "Ropa",
      Feeding: "Alimentación",
      "Bath & Care": "Baño y cuidado",
      "Travel & Gear": "Paseo y viaje",
      "Toys & Books": "Juguetes y libros",
    },
    themes: {
      sage: {
        name: "Salvia Natural",
        vibe: "Botánicos serenos y terrosos",
      },
      blossom: {
        name: "Flor Suave",
        vibe: "Rubor cálido y pétalos de rosa",
      },
      sky: {
        name: "Azul Cielo",
        vibe: "Nubes ligeras y mezclilla suave",
      },
      lemon: {
        name: "Limón Soleado",
        vibe: "Brillo alegre color crema",
      },
      lavender: {
        name: "Sueño Lavanda",
        vibe: "Crepúsculo suave y lila",
      },
    },
  },
};

export function normalizeLanguage(language) {
  return SUPPORTED_LANGUAGES.includes(language) ? language : DEFAULT_LANGUAGE;
}

function resolveKey(dict, key) {
  if (!dict || !key) return undefined;
  return key.split(".").reduce((acc, part) => (acc && acc[part] !== undefined ? acc[part] : undefined), dict);
}

export function interpolate(template, vars = {}) {
  if (typeof template !== "string") return "";
  return template.replace(/\{(\w+)\}/g, (_, token) =>
    vars[token] !== undefined && vars[token] !== null ? String(vars[token]) : `{${token}}`
  );
}

export function translate(language, key, vars) {
  const lang = normalizeLanguage(language);
  const raw = resolveKey(translations[lang], key) ?? resolveKey(translations[DEFAULT_LANGUAGE], key);
  if (typeof raw !== "string") return key;
  return vars ? interpolate(raw, vars) : raw;
}

export function getLocale(language) {
  return normalizeLanguage(language) === "es" ? "es-ES" : "en-US";
}

export function formatDueDate(dueDate, language = DEFAULT_LANGUAGE) {
  if (!dueDate) return "";
  const parsed = new Date(`${dueDate}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return dueDate;
  return parsed.toLocaleDateString(getLocale(language), {
    month: "long",
    day: "numeric",
    year: "numeric",
  });
}

export function formatShortDate(dateStr, language = DEFAULT_LANGUAGE) {
  if (!dateStr) return "";
  const parsed = new Date(dateStr);
  if (Number.isNaN(parsed.getTime())) return "";
  return parsed.toLocaleDateString(getLocale(language), {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function tSex(sex, language = DEFAULT_LANGUAGE) {
  const lang = normalizeLanguage(language);
  return (
    translations[lang].sex[sex] ||
    translations[DEFAULT_LANGUAGE].sex[sex] ||
    translations[lang].sex.surprise
  );
}

export function tPriority(priority, language = DEFAULT_LANGUAGE) {
  const lang = normalizeLanguage(language);
  return (
    translations[lang].priority[priority] ||
    translations[DEFAULT_LANGUAGE].priority[priority] ||
    translations[lang].itemCard.wishlistFallback
  );
}

export function tCategory(category, language = DEFAULT_LANGUAGE) {
  const lang = normalizeLanguage(language);
  return (
    translations[lang].categories[category] ||
    translations[DEFAULT_LANGUAGE].categories[category] ||
    category
  );
}

export function tTheme(themeId, language = DEFAULT_LANGUAGE) {
  const lang = normalizeLanguage(language);
  return (
    translations[lang].themes[themeId] ||
    translations[DEFAULT_LANGUAGE].themes[themeId] || { name: themeId, vibe: "" }
  );
}

export function createTranslator(language = DEFAULT_LANGUAGE) {
  const lang = normalizeLanguage(language);
  return {
    language: lang,
    t: (key, vars) => translate(lang, key, vars),
    formatDueDate: (dueDate) => formatDueDate(dueDate, lang),
    formatShortDate: (dateStr) => formatShortDate(dateStr, lang),
    tSex: (sex) => tSex(sex, lang),
    tPriority: (priority) => tPriority(priority, lang),
    tCategory: (category) => tCategory(category, lang),
    tTheme: (themeId) => tTheme(themeId, lang),
  };
}

const I18nContext = createContext(null);

export function TranslationProvider({ language = DEFAULT_LANGUAGE, children }) {
  const translator = createTranslator(language);
  return createElement(I18nContext.Provider, { value: translator }, children);
}

export function useTranslation(explicitLanguage) {
  const ctx = useContext(I18nContext);
  if (explicitLanguage) {
    return createTranslator(explicitLanguage);
  }
  return ctx || createTranslator(DEFAULT_LANGUAGE);
}
