<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { API_URL, apiFetch } from '../services/api'
import { useAuth } from '../composables/useAuth'
import AppHeader from '../components/AppHeader.vue'
import GuestOrders from '../components/GuestOrders.vue'

const route = useRoute()
const auth = useAuth()

const restaurant = ref(null)
const loading = ref(true)
const error = ref('')
const activeCategory = ref(null)
const canEdit = ref(false)

const table = ref(null)
const tableError = ref('')

const cart = ref({})
const cartOpen = ref(false)
const submitting = ref(false)
const orderError = ref('')
const receipt = ref(null)

const guestOrders = ref([])
const guestOrdersOpen = ref(false)
const storageWarning = ref('')

const menuRefreshWarning = ref('')
const refreshingMenu = ref(false)

let accessRequest = 0
let menuRequest = 0
let refreshTimer = null
let disposed = false

const token = computed(() =>
  typeof route.query.table === 'string'
    ? route.query.table
    : ''
)

const restaurantSlug = computed(() =>
  restaurant.value?.slug ?? String(route.params.slug ?? '')
)

function base() {
  return `${API_URL}/api/restaurants/${encodeURIComponent(String(route.params.slug))}`
}

const storageKey = computed(() => {
  if (!restaurant.value || !table.value || !token.value) return ''

  return `dineria-orders:${restaurant.value.id}:${token.value}`
})

function readSavedOrders(key) {
  if (!key) return []

  try {
    const raw = localStorage.getItem(key)

    if (!raw) return []

    const parsed = JSON.parse(raw)

    if (!Array.isArray(parsed)) return []

    return parsed.filter(entry =>
      entry &&
      Number.isInteger(entry.id) &&
      typeof entry.tracking_token === 'string' &&
      /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
        entry.tracking_token
      )
    )

  } catch {
    return []
  }
}

function loadSavedOrders() {
  guestOrders.value = readSavedOrders(storageKey.value)
}

function saveOrders(key, entries) {
  if (!key) return false

  try {
    localStorage.setItem(key, JSON.stringify(entries))
    return true
  } catch {
    return false
  }
}

function rememberOrder(order, key) {
  if (!order?.tracking_token || !key) return false

  const entries = new Map(
    readSavedOrders(key).map(entry => [entry.id, entry])
  )

  if (storageKey.value === key) {
    for (const entry of guestOrders.value) {
      entries.set(entry.id, entry)
    }
  }

  entries.set(order.id, {
    id: order.id,
    tracking_token: order.tracking_token
  })

  const updated = [...entries.values()]

  if (storageKey.value === key) {
    guestOrders.value = updated
  }

  return saveOrders(key, updated)
}

function forgetOrder(orderId) {
  const key = storageKey.value

  const entries = new Map(
    readSavedOrders(key).map(entry => [entry.id, entry])
  )

  for (const entry of guestOrders.value) {
    entries.set(entry.id, entry)
  }

  entries.delete(orderId)

  const updated = [...entries.values()]
  guestOrders.value = updated

  if (!saveOrders(key, updated)) {
    storageWarning.value = 'Promjena nije spremljena u preglednik.'
  }
}

function handleStorage(event) {
  if (event.key === storageKey.value || event.key === null) {
    loadSavedOrders()
  }
}

function openGuestOrders() {
  cartOpen.value = false
  guestOrdersOpen.value = true
}

async function checkAccess() {
  const request = ++accessRequest
  const restaurantId = restaurant.value?.id

  canEdit.value = false

  if (!restaurantId) return

  try {
    const response = await apiFetch('/api/my/restaurants')

    if (!response.ok) return

    const restaurants = await response.json()

    if (
      disposed ||
      request !== accessRequest ||
      restaurant.value?.id !== restaurantId
    ) return

    canEdit.value = restaurants.some(
      item => item.id === restaurantId
    )

  } catch {
    if (request === accessRequest) {
      canEdit.value = false
    }
  }
}

async function loadMenu() {
  const request = ++menuRequest
  const url = base()
  const currentToken = token.value

  accessRequest++

  loading.value = true
  error.value = ''
  restaurant.value = null
  table.value = null
  tableError.value = ''
  activeCategory.value = null
  canEdit.value = false

  cart.value = {}
  cartOpen.value = false
  submitting.value = false
  orderError.value = ''
  receipt.value = null

  guestOrders.value = []
  guestOrdersOpen.value = false
  storageWarning.value = ''
  menuRefreshWarning.value = ''
  refreshingMenu.value = false

  try {
    const response = await fetch(`${url}/menu`, {
      cache: 'no-store'
    })

    if (!response.ok) {
      throw new Error('Restoran nije pronađen ili jelovnik nije dostupan.')
    }

    const menu = await response.json()

    if (disposed || request !== menuRequest) return

    restaurant.value = menu

    if (currentToken) {
      try {
        const tableResponse = await fetch(
          `${url}/table-context?qr_token=${encodeURIComponent(currentToken)}`,
          { cache: 'no-store' }
        )

        if (!tableResponse.ok) {
          throw new Error('QR kod stola nije valjan.')
        }

        const context = await tableResponse.json()

        if (disposed || request !== menuRequest) return

        if (context.restaurant_id !== menu.id) {
          throw new Error('QR kod ne pripada ovom restoranu.')
        }

        table.value = context
        loadSavedOrders()

      } catch (err) {
        if (request !== menuRequest || disposed) return

        table.value = null
        tableError.value = err.message
      }
    }

    checkAccess()

  } catch (err) {
    if (request === menuRequest && !disposed) {
      error.value = err.message
    }
  } finally {
    if (request === menuRequest && !disposed) {
      loading.value = false
    }
  }
}

// AUTOMATSKO OSVJEŽAVANJE JELOVNIKA

async function refreshMenu(force = false) {
  if (
    disposed ||
    loading.value ||
    refreshingMenu.value ||
    !restaurant.value ||
    (submitting.value && !force)
  ) return

  const request = menuRequest
  const restaurantId = restaurant.value.id
  const url = base()

  refreshingMenu.value = true

  try {
    const response = await fetch(`${url}/menu`, {
      cache: 'no-store'
    })

    if (!response.ok) {
      throw new Error('Osvježavanje jelovnika nije uspjelo.')
    }

    const updatedMenu = await response.json()

    if (
      disposed ||
      request !== menuRequest ||
      updatedMenu.id !== restaurantId
    ) return

    restaurant.value = updatedMenu
    menuRefreshWarning.value = ''

    if (
      activeCategory.value !== null &&
      !updatedMenu.categories.some(
        category => category.id === activeCategory.value
      )
    ) {
      activeCategory.value = null
    }

  } catch {
    if (request === menuRequest && !disposed) {
      menuRefreshWarning.value =
        'Jelovnik se trenutačno ne može osvježiti. Pokušat ćemo ponovno.'
    }
  } finally {
    if (request === menuRequest && !disposed) {
      refreshingMenu.value = false
    }
  }
}

const visibleCategories = computed(() => {
  const categories = restaurant.value?.categories ?? []

  if (activeCategory.value === null) {
    return categories
  }

  return categories.filter(
    category => category.id === activeCategory.value
  )
})

const allProducts = computed(() =>
  (restaurant.value?.categories ?? []).flatMap(
    category => category.products
  )
)

const productMap = computed(() =>
  new Map(
    allProducts.value.map(product => [product.id, product])
  )
)

const cartItems = computed(() => {
  return Object.values(cart.value).map(entry => {
    const currentProduct = productMap.value.get(entry.id)

    if (!currentProduct) {
      return {
        ...entry,
        is_available: false,
        removed: true
      }
    }

    return {
      ...entry,
      ...currentProduct,
      quantity: entry.quantity,
      removed: false
    }
  })
})

const cartCount = computed(() =>
  cartItems.value.reduce(
    (total, product) => total + product.quantity,
    0
  )
)

const cartTotal = computed(() => {
  const cents = cartItems.value.reduce(
    (total, product) =>
      total + Math.round(Number(product.price) * 100) * product.quantity,
    0
  )

  return cents / 100
})

const unavailableCartItems = computed(() =>
  cartItems.value.filter(
    product => product.is_available === false || product.removed
  )
)

const hasUnavailableItems = computed(() =>
  unavailableCartItems.value.length > 0
)

function formatPrice(price) {
  return new Intl.NumberFormat('hr-HR', {
    style: 'currency',
    currency: 'EUR'
  }).format(Number(price))
}

function getQuantity(productId) {
  return cart.value[productId]?.quantity ?? 0
}

function changeQuantity(productId, amount) {
  if (!table.value || submitting.value) return

  const existing = cart.value[productId]
  const currentProduct = productMap.value.get(productId)

  if (
    amount > 0 &&
    (!currentProduct || currentProduct.is_available === false)
  ) {
    return
  }

  const quantity = (existing?.quantity ?? 0) + amount

  if (quantity > 99) return

  if (
    !existing &&
    quantity > 0 &&
    Object.keys(cart.value).length >= 50
  ) {
    orderError.value = 'Najviše 50 različitih proizvoda po narudžbi.'
    return
  }

  if (quantity <= 0) {
    delete cart.value[productId]
  } else {
    cart.value[productId] = {
      ...(currentProduct ?? existing),
      quantity
    }
  }

  receipt.value = null
  orderError.value = ''
}

function removeProduct(productId) {
  if (submitting.value) return

  delete cart.value[productId]
  orderError.value = ''
}

function openCart() {
  if (!table.value || !cartCount.value) return

  guestOrdersOpen.value = false
  cartOpen.value = true

  refreshMenu()
}

function closeCart() {
  if (submitting.value) return

  cartOpen.value = false
}

async function submitOrder() {
  if (
    submitting.value ||
    !table.value ||
    !cartItems.value.length ||
    hasUnavailableItems.value
  ) return

  const request = menuRequest
  const key = storageKey.value
  const url = base()

  submitting.value = true
  orderError.value = ''
  receipt.value = null

  try {
    const payload = {
      qr_token: token.value,
      items: cartItems.value.map(product => ({
        product_id: product.id,
        quantity: product.quantity
      }))
    }

    const response = await fetch(`${url}/orders`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(payload)
    })

    let body = null

    try {
      body = await response.json()
    } catch {}

    if (!response.ok) {
      if (
        (response.status === 409 || response.status === 422) &&
        request === menuRequest
      ) {
        await refreshMenu(true)
      }

      throw new Error(
        typeof body?.detail === 'string'
          ? body.detail
          : 'Slanje narudžbe nije uspjelo.'
      )
    }

    if (!body?.id || !body?.tracking_token) {
      throw new Error(
        'Narudžba je možda spremljena, ali odgovor nije potpun. Provjeri s osobljem prije ponovnog slanja.'
      )
    }

    const stored = rememberOrder(body, key)

    if (disposed || request !== menuRequest) return

    receipt.value = body
    cart.value = {}
    cartOpen.value = false

    if (!stored) {
      storageWarning.value =
        'Narudžba je poslana, ali preglednik nije mogao trajno spremiti podatke za praćenje.'
    }

    guestOrdersOpen.value = true

  } catch (err) {
    if (request === menuRequest && !disposed) {
      orderError.value = err instanceof TypeError
        ? 'Veza je prekinuta. Narudžba je možda zaprimljena. Provjeri s osobljem prije ponovnog slanja.'
        : err.message
    }
  } finally {
    if (request === menuRequest && !disposed) {
      submitting.value = false
    }
  }
}

watch(
  () => [route.params.slug, route.query.table],
  loadMenu,
  { immediate: true }
)

watch(
  () => auth.user?.value ?? auth.user,
  checkAccess
)

onMounted(() => {
  window.addEventListener('storage', handleStorage)

  refreshTimer = window.setInterval(() => {
    if (document.visibilityState === 'visible') {
      refreshMenu()
    }
  }, 15000)

  document.addEventListener('visibilitychange', handleVisibility)
})

function handleVisibility() {
  if (document.visibilityState === 'visible') {
    refreshMenu()
  }
}

onUnmounted(() => {
  disposed = true
  menuRequest++
  accessRequest++

  if (refreshTimer !== null) {
    window.clearInterval(refreshTimer)
  }

  window.removeEventListener('storage', handleStorage)
  document.removeEventListener('visibilitychange', handleVisibility)
})
</script>

<template>
  <div class="min-h-screen bg-stone-50 text-stone-900">

    <AppHeader
      mode="menu"
      :menu-slug="restaurantSlug"
      :can-edit="canEdit"
    />

    <main
      class="mx-auto max-w-6xl px-5 py-8"
      :class="{ 'pb-36': table && cartCount > 0 }"
    >

      <div
        v-if="loading"
        class="py-20 text-center text-stone-500"
      >
        Učitavanje jelovnika...
      </div>

      <div
        v-else-if="error"
        class="rounded-2xl border border-red-200 bg-red-50 p-6 text-red-700"
      >
        {{ error }}
      </div>

      <template v-else-if="restaurant">

        <!-- NASLOV RESTORANA -->

        <section class="mb-8 rounded-3xl bg-orange-500 p-7 text-white sm:p-10">

          <p class="mb-3 text-xs font-semibold uppercase tracking-widest text-orange-100">
            Digitalni jelovnik
          </p>

          <h1 class="text-3xl font-bold sm:text-5xl">
            {{ restaurant.name }}
          </h1>

          <p
            v-if="restaurant.description"
            class="mt-4 max-w-2xl leading-7 text-orange-50"
          >
            {{ restaurant.description }}
          </p>

          <div
            v-if="table"
            class="mt-6 inline-flex rounded-full bg-white/20 px-4 py-2 text-sm font-semibold"
          >
            Stol {{ table.table_number }}
          </div>

        </section>

        <!-- NEVALJANI QR KOD -->

        <div
          v-if="tableError"
          class="mb-6 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800"
        >
          {{ tableError }}
          Jelovnik možeš pregledavati, ali naručivanje nije dostupno.
        </div>

        <!-- MOJE NARUDŽBE -->

        <div v-if="table" class="mb-6 flex flex-wrap items-center justify-between gap-3">

          <p class="text-sm text-stone-500">
            Naručuj izravno sa svojeg stola.
          </p>

          <button
            type="button"
            @click="openGuestOrders"
            class="flex items-center gap-2 rounded-xl border border-orange-200 bg-white px-4 py-3 text-sm font-semibold text-orange-600 transition hover:bg-orange-50"
          >
            Moje narudžbe

            <span
              v-if="guestOrders.length"
              class="rounded-full bg-orange-100 px-2 py-0.5 text-xs text-orange-700"
            >
              {{ guestOrders.length }}
            </span>
          </button>

        </div>

        <div
          v-if="storageWarning"
          class="mb-6 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800"
        >
          {{ storageWarning }}
        </div>

        <div
          v-if="menuRefreshWarning"
          class="mb-6 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800"
        >
          {{ menuRefreshWarning }}
        </div>

        <!-- USPJEŠNA NARUDŽBA -->

        <div
          v-if="receipt"
          class="mb-6 rounded-2xl border border-green-200 bg-green-50 p-5"
        >
          <h3 class="font-bold text-green-800">
            Narudžba #{{ receipt.id }} uspješno je poslana!
          </h3>

          <p class="mt-2 text-sm text-green-700">
            Osoblje restorana zaprimilo je tvoju narudžbu.
          </p>

          <button
            type="button"
            @click="openGuestOrders"
            class="mt-3 text-sm font-semibold text-green-800 underline"
          >
            Prati narudžbu
          </button>
        </div>

        <!-- KATEGORIJE -->

        <nav class="mb-8 flex gap-2 overflow-x-auto pb-2">

          <button
            type="button"
            @click="activeCategory = null"
            class="shrink-0 rounded-full px-5 py-2.5 text-sm font-semibold transition"
            :class="activeCategory === null
              ? 'bg-orange-500 text-white'
              : 'border border-stone-200 bg-white text-stone-600 hover:bg-orange-50'"
          >
            Sve
          </button>

          <button
            v-for="category in restaurant.categories"
            :key="category.id"
            type="button"
            @click="activeCategory = category.id"
            class="shrink-0 rounded-full px-5 py-2.5 text-sm font-semibold transition"
            :class="activeCategory === category.id
              ? 'bg-orange-500 text-white'
              : 'border border-stone-200 bg-white text-stone-600 hover:bg-orange-50'"
          >
            {{ category.name }}
          </button>

        </nav>

        <p
          v-if="restaurant.categories.length === 0"
          class="rounded-2xl border border-stone-200 bg-white p-6 text-stone-500"
        >
          Jelovnik još nema proizvoda.
        </p>

        <!-- PROIZVODI -->

        <section
          v-for="category in visibleCategories"
          :key="category.id"
          class="mb-10"
        >

          <h2 class="mb-5 text-2xl font-bold">
            {{ category.name }}
          </h2>

          <div class="grid gap-4 sm:grid-cols-2">

            <article
              v-for="product in category.products"
              :key="product.id"
              class="relative flex gap-4 overflow-hidden rounded-2xl border border-stone-200 bg-white p-4 shadow-sm transition"
              :class="{ 'bg-stone-100': product.is_available === false }"
            >

              <img
                v-if="product.image_url"
                :src="product.image_url"
                :alt="product.name"
                loading="lazy"
                class="h-24 w-24 shrink-0 rounded-xl object-cover sm:h-28 sm:w-28"
                :class="{ 'grayscale opacity-50': product.is_available === false }"
              />

              <div
                v-else
                class="flex h-24 w-24 shrink-0 items-center justify-center rounded-xl bg-stone-100 text-xs text-stone-400 sm:h-28 sm:w-28"
              >
                Bez slike
              </div>

              <div class="flex min-w-0 flex-1 flex-col justify-between">

                <div>
                  <h3
                    class="font-bold"
                    :class="{ 'text-stone-500': product.is_available === false }"
                  >
                    {{ product.name }}
                  </h3>

                  <p
                    v-if="product.description"
                    class="mt-1 text-sm leading-5 text-stone-500"
                  >
                    {{ product.description }}
                  </p>
                </div>

                <div class="mt-4 flex flex-wrap items-center justify-between gap-2">

                  <span
                    class="font-bold"
                    :class="product.is_available === false
                      ? 'text-stone-400'
                      : 'text-orange-600'"
                  >
                    {{ formatPrice(product.price) }}
                  </span>

                  <!-- NEDOSTUPAN PROIZVOD -->

                  <div
                    v-if="product.is_available === false"
                    class="flex flex-wrap items-center gap-2"
                  >
                    <span class="rounded-lg bg-red-50 px-2.5 py-1.5 text-xs font-semibold text-red-600">
                      Nedostupno
                    </span>

                    <button
                      v-if="table && getQuantity(product.id) > 0"
                      type="button"
                      @click="removeProduct(product.id)"
                      :disabled="submitting"
                      class="text-xs font-medium text-red-600 underline disabled:opacity-50"
                    >
                      Ukloni
                    </button>
                  </div>

                  <!-- DOSTUPAN PROIZVOD -->

                  <div
                    v-else-if="table"
                    class="flex items-center gap-2"
                  >

                    <button
                      v-if="getQuantity(product.id) > 0"
                      type="button"
                      @click="changeQuantity(product.id, -1)"
                      :disabled="submitting"
                      :aria-label="`Smanji količinu: ${product.name}`"
                      class="flex h-9 w-9 items-center justify-center rounded-lg border border-stone-200 bg-white text-xl font-semibold text-stone-600 hover:bg-stone-100 disabled:opacity-50"
                    >
                      −
                    </button>

                    <span
                      v-if="getQuantity(product.id) > 0"
                      class="min-w-5 text-center text-sm font-semibold"
                    >
                      {{ getQuantity(product.id) }}
                    </span>

                    <button
                      type="button"
                      @click="changeQuantity(product.id, 1)"
                      :disabled="submitting || getQuantity(product.id) >= 99"
                      :aria-label="`Dodaj proizvod: ${product.name}`"
                      class="flex h-9 w-9 items-center justify-center rounded-lg bg-orange-500 text-xl font-semibold text-white hover:bg-orange-600 disabled:opacity-50"
                    >
                      +
                    </button>

                  </div>
                </div>
              </div>
            </article>

          </div>

          <p
            v-if="category.products.length === 0"
            class="text-sm text-stone-400"
          >
            U ovoj kategoriji još nema proizvoda.
          </p>

        </section>

      </template>

    </main>

    <!-- DONJA TRAKA KOŠARICE -->

    <div
      v-if="table && cartCount > 0 && !cartOpen && !guestOrdersOpen"
      class="fixed inset-x-0 bottom-0 z-40 border-t border-stone-200 bg-white p-4 shadow-lg"
    >
      <div class="mx-auto max-w-3xl">

        <p
          v-if="hasUnavailableItems"
          class="mb-3 text-center text-sm font-medium text-red-600"
        >
          Neki proizvodi u košarici više nisu dostupni.
        </p>

        <button
          type="button"
          @click="openCart"
          class="flex w-full items-center justify-between rounded-xl bg-orange-500 px-5 py-4 font-semibold text-white hover:bg-orange-600"
        >

          <span class="flex items-center gap-3">

            <span class="rounded-lg bg-white/20 px-2.5 py-1 text-sm">
              {{ cartCount }}
            </span>

            Pogledaj košaricu

          </span>

          <span>{{ formatPrice(cartTotal) }}</span>

        </button>

      </div>
    </div>

    <!-- KOŠARICA -->

    <Teleport to="body">

      <div
        v-if="cartOpen && table"
        class="fixed inset-0 z-50 flex items-end justify-center bg-black/50 sm:items-center sm:p-4"
        @click.self="closeCart"
      >

        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="cart-title"
          class="flex max-h-[90vh] w-full max-w-lg flex-col overflow-hidden rounded-t-3xl bg-white shadow-xl sm:rounded-3xl"
        >

          <header class="flex items-center justify-between border-b border-stone-100 p-6">

            <div>
              <h2 id="cart-title" class="text-2xl font-bold">
                Tvoja košarica
              </h2>

              <p class="mt-1 text-sm text-stone-500">
                Stol {{ table.table_number }}
              </p>
            </div>

            <button
              type="button"
              @click="closeCart"
              :disabled="submitting"
              aria-label="Zatvori košaricu"
              class="text-3xl text-stone-400 hover:text-stone-700 disabled:opacity-50"
            >
              &times;
            </button>

          </header>

          <div class="flex-1 overflow-y-auto p-6">

            <div
              v-if="hasUnavailableItems"
              class="mb-5 rounded-xl border border-red-200 bg-red-50 p-4"
            >
              <p class="text-sm font-semibold text-red-700">
                Neki proizvodi više nisu dostupni.
              </p>

              <p class="mt-1 text-xs leading-5 text-red-600">
                Ukloni nedostupne proizvode prije slanja narudžbe.
              </p>
            </div>

            <div
              v-if="cartItems.length === 0"
              class="py-8 text-center text-stone-500"
            >
              Košarica je prazna.
            </div>

            <div class="divide-y divide-stone-100">

              <div
                v-for="product in cartItems"
                :key="product.id"
                class="flex items-start gap-3 py-4"
              >

                <img
                  v-if="product.image_url"
                  :src="product.image_url"
                  :alt="product.name"
                  class="h-16 w-16 shrink-0 rounded-xl object-cover"
                  :class="{ 'grayscale opacity-50': product.is_available === false }"
                />

                <div class="min-w-0 flex-1">

                  <h3 class="font-semibold">
                    {{ product.name }}
                  </h3>

                  <p class="mt-1 text-sm text-stone-500">
                    {{ formatPrice(product.price) }} / kom
                  </p>

                  <template v-if="product.is_available === false">

                    <p class="mt-2 text-xs font-semibold text-red-600">
                      {{ product.removed
                        ? 'Proizvod više nije u jelovniku.'
                        : 'Proizvod trenutačno nije dostupan.' }}
                    </p>

                    <button
                      type="button"
                      @click="removeProduct(product.id)"
                      :disabled="submitting"
                      class="mt-2 text-sm font-semibold text-red-600 underline disabled:opacity-50"
                    >
                      Ukloni iz košarice
                    </button>

                  </template>

                  <div v-else class="mt-3 flex items-center gap-3">

                    <button
                      type="button"
                      @click="changeQuantity(product.id, -1)"
                      :disabled="submitting"
                      class="flex h-8 w-8 items-center justify-center rounded-lg border border-stone-200 text-lg disabled:opacity-50"
                    >
                      −
                    </button>

                    <span class="text-sm font-semibold">
                      {{ product.quantity }}
                    </span>

                    <button
                      type="button"
                      @click="changeQuantity(product.id, 1)"
                      :disabled="submitting || product.quantity >= 99"
                      class="flex h-8 w-8 items-center justify-center rounded-lg bg-orange-500 text-lg text-white disabled:opacity-50"
                    >
                      +
                    </button>

                  </div>
                </div>

                <span
                  class="shrink-0 text-sm font-bold"
                  :class="product.is_available === false
                    ? 'text-stone-400 line-through'
                    : 'text-stone-900'"
                >
                  {{ formatPrice(Number(product.price) * product.quantity) }}
                </span>

              </div>

            </div>

            <p
              v-if="orderError"
              role="alert"
              class="mt-4 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
            >
              {{ orderError }}
            </p>

          </div>

          <footer class="border-t border-stone-200 p-6">

            <div class="mb-5 flex items-center justify-between">

              <span class="font-semibold text-stone-600">
                Ukupno
              </span>

              <span class="text-2xl font-bold">
                {{ formatPrice(cartTotal) }}
              </span>

            </div>

            <button
              type="button"
              @click="submitOrder"
              :disabled="submitting || cartItems.length === 0 || hasUnavailableItems"
              class="w-full rounded-xl bg-orange-500 px-5 py-4 font-semibold text-white transition hover:bg-orange-600 disabled:cursor-not-allowed disabled:bg-stone-300"
            >
              {{
                submitting
                  ? 'Slanje narudžbe...'
                  : hasUnavailableItems
                    ? 'Ukloni nedostupne proizvode'
                    : 'Pošalji narudžbu'
              }}
            </button>

          </footer>

        </div>
      </div>

    </Teleport>

    <!-- PRAĆENJE NARUDŽBI -->

    <GuestOrders
      v-if="guestOrdersOpen && table"
      :entries="guestOrders"
      @close="guestOrdersOpen = false"
      @forget="forgetOrder"
    />

  </div>
</template>