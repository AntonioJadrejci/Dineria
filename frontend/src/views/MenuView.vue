<script setup>
import {
  ref,
  computed,
  watch,
  onUnmounted
} from 'vue'

import { useRoute } from 'vue-router'
import { API_URL, apiFetch } from '../services/api'
import { useAuth } from '../composables/useAuth'

import AppHeader from '../components/AppHeader.vue'
import GuestOrders from '../components/GuestOrders.vue'

const route = useRoute()
const { user, authReady } = useAuth()

const restaurant = ref(null)
const loading = ref(true)
const error = ref('')
const activeCategory = ref('all')
const canEdit = ref(false)

const table = ref(null)
const tableError = ref('')

// KOŠARICA

const cart = ref({})
const cartOpen = ref(false)
const submitting = ref(false)
const orderError = ref('')
const receipt = ref(null)

// GOSTOVE NARUDŽBE

const guestOrders = ref([])
const guestOrdersOpen = ref(false)
const storageWarning = ref('')

let accessRequest = 0
let menuRequest = 0

const token = computed(() => {
  return typeof route.query.table === 'string'
    ? route.query.table
    : ''
})

const base = () => {
  return `${API_URL}/api/restaurants/${encodeURIComponent(route.params.slug)}`
}

const storageKey = computed(() => {
  if (!restaurant.value || !table.value || !token.value) {
    return ''
  }

  return `dineria-orders:${restaurant.value.id}:${token.value}`
})

// SPREMANJE NARUDŽBI U PREGLEDNIK

function readSavedOrders(key) {
  if (!key) return []

  try {
    const saved = localStorage.getItem(key)

    if (!saved) return []

    const parsed = JSON.parse(saved)

    if (!Array.isArray(parsed)) {
      return []
    }

    return parsed.filter(entry =>
      Number.isInteger(entry.id) &&
      entry.id > 0 &&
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
  guestOrders.value = readSavedOrders(
    storageKey.value
  )
}

function saveOrders(key, entries) {
  if (!key) return false

  try {
    localStorage.setItem(
      key,
      JSON.stringify(entries)
    )

    return true

  } catch {
    return false
  }
}

function rememberOrder(order, key) {
  if (!order.tracking_token || !key) {
    return false
  }

  const saved = readSavedOrders(key)

  const current = key === storageKey.value
    ? guestOrders.value
    : []

  const entries = new Map(
    [...saved, ...current].map(entry => [
      entry.id,
      entry
    ])
  )

  entries.set(order.id, {
    id: order.id,
    tracking_token: order.tracking_token
  })

  const updated = [...entries.values()]
    .sort((a, b) => b.id - a.id)

  if (key === storageKey.value) {
    guestOrders.value = updated
  }

  return saveOrders(key, updated)
}

function forgetOrder(orderId) {
  const key = storageKey.value

  if (!key) return

  const entries = new Map(
    [
      ...readSavedOrders(key),
      ...guestOrders.value
    ].map(entry => [entry.id, entry])
  )

  entries.delete(orderId)

  guestOrders.value = [...entries.values()]
    .sort((a, b) => b.id - a.id)

  if (!saveOrders(key, guestOrders.value)) {
    storageWarning.value =
      'Promjene nije moguće trajno spremiti u preglednik.'
  }
}

function openGuestOrders() {
  cartOpen.value = false
  guestOrdersOpen.value = true
}

function handleStorageChange(event) {
  if (
    event.key === storageKey.value ||
    event.key === null
  ) {
    loadSavedOrders()
  }
}

// API GREŠKE

async function readError(response, fallback) {
  try {
    const body = await response.json()

    return typeof body.detail === 'string'
      ? body.detail
      : fallback

  } catch {
    return fallback
  }
}

// PROVJERA ADMIN PRISTUPA

async function checkAccess() {
  const requestId = ++accessRequest

  canEdit.value = false

  if (
    !authReady.value ||
    !user.value ||
    !restaurant.value
  ) {
    return
  }

  try {
    const response = await apiFetch(
      '/api/my/restaurants'
    )

    if (!response.ok) return

    const restaurants = await response.json()

    if (requestId === accessRequest) {
      canEdit.value = restaurants.some(
        item => item.id === restaurant.value?.id
      )
    }

  } catch {
    if (requestId === accessRequest) {
      canEdit.value = false
    }
  }
}

// UČITAVANJE JELOVNIKA

async function loadMenu() {
  const request = ++menuRequest

  ++accessRequest

  const url = base()
  const qr = token.value

  loading.value = true

  error.value = ''
  tableError.value = ''
  orderError.value = ''
  storageWarning.value = ''

  restaurant.value = null
  table.value = null

  cart.value = {}
  receipt.value = null

  cartOpen.value = false
  submitting.value = false
  canEdit.value = false
  activeCategory.value = 'all'

  guestOrders.value = []
  guestOrdersOpen.value = false

  try {
    const response = await fetch(
      `${url}/menu`
    )

    if (!response.ok) {
      throw new Error(
        'Jelovnik nije moguće učitati.'
      )
    }

    const menu = await response.json()

    if (request !== menuRequest) return

    restaurant.value = menu

    if (qr) {
      try {
        const response = await fetch(
          `${url}/table-context?qr_token=${encodeURIComponent(qr)}`
        )

        if (!response.ok) {
          throw new Error(
            await readError(
              response,
              'QR kod stola nije valjan ili trenutno nije dostupan.'
            )
          )
        }

        const context = await response.json()

        if (request !== menuRequest) return

        if (context.restaurant_id !== menu.id) {
          throw new Error(
            'QR kod ne pripada ovom restoranu.'
          )
        }

        table.value = context

        loadSavedOrders()

      } catch (err) {
        if (request === menuRequest) {
          tableError.value = err.message
        }
      }
    }

    if (request === menuRequest) {
      checkAccess()
    }

  } catch (err) {
    if (request === menuRequest) {
      error.value = err.message
    }

  } finally {
    if (request === menuRequest) {
      loading.value = false
    }
  }
}

// KATEGORIJE

const visibleCategories = computed(() => {
  if (!restaurant.value) return []

  if (activeCategory.value === 'all') {
    return restaurant.value.categories
  }

  return restaurant.value.categories.filter(
    category => category.id === activeCategory.value
  )
})

// PROIZVODI U KOŠARICI

const cartItems = computed(() => {
  return (restaurant.value?.categories ?? [])
    .flatMap(category => category.products)
    .filter(product => cart.value[product.id] > 0)
    .map(product => ({
      ...product,
      quantity: cart.value[product.id]
    }))
})

const count = computed(() => {
  return cartItems.value.reduce(
    (sum, product) => sum + product.quantity,
    0
  )
})

const total = computed(() => {
  return cartItems.value.reduce(
    (sum, product) =>
      sum +
      Math.round(Number(product.price) * 100) *
      product.quantity,
    0
  ) / 100
})

function formatPrice(price) {
  return new Intl.NumberFormat('hr-HR', {
    style: 'currency',
    currency: 'EUR'
  }).format(Number(price))
}

// PROMJENA KOLIČINE

function changeQuantity(product, delta) {
  if (!table.value || submitting.value) {
    return
  }

  const current = cart.value[product.id] || 0

  if (
    !current &&
    delta > 0 &&
    cartItems.value.length >= 50
  ) {
    return
  }

  const next = Math.max(
    0,
    Math.min(99, current + delta)
  )

  if (next) {
    cart.value[product.id] = next
  } else {
    delete cart.value[product.id]
  }

  receipt.value = null
}

// SLANJE NARUDŽBE

async function submitOrder() {
  if (
    !table.value ||
    !count.value ||
    submitting.value
  ) {
    return
  }

  const request = menuRequest
  const key = storageKey.value
  const url = base()

  submitting.value = true
  orderError.value = ''

  const payload = {
    qr_token: token.value,
    items: cartItems.value.map(product => ({
      product_id: product.id,
      quantity: product.quantity
    }))
  }

  try {
    const response = await fetch(
      `${url}/orders`,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify(payload)
      }
    )

    if (!response.ok) {
      throw new Error(
        await readError(
          response,
          'Narudžba nije potvrđena. Provjerite s osobljem prije ponovnog slanja.'
        )
      )
    }

    const result = await response.json()

    // Spremamo token čak i ako se gost
    // prebacio na drugi jelovnik tijekom zahtjeva.
    const saved = rememberOrder(result, key)

    if (request !== menuRequest) return

    receipt.value = result
    cart.value = {}
    cartOpen.value = false

    if (!saved) {
      storageWarning.value =
        'Narudžba je zaprimljena, ali praćenje nije moguće trajno spremiti u preglednik. Nemojte zatvarati stranicu.'
    }

    if (result.tracking_token) {
      guestOrdersOpen.value = true
    }

  } catch (err) {
    if (request === menuRequest) {
      orderError.value =
        err.message === 'Failed to fetch'
          ? 'Veza je prekinuta. Provjerite s osobljem je li narudžba zaprimljena prije ponovnog slanja.'
          : err.message
    }

  } finally {
    if (request === menuRequest) {
      submitting.value = false
    }
  }
}

// WATCHERS

watch(
  () => [
    route.params.slug,
    route.query.table
  ],
  loadMenu,
  { immediate: true }
)

watch(
  [user, authReady],
  checkAccess
)

window.addEventListener(
  'storage',
  handleStorageChange
)

onUnmounted(() => {
  menuRequest++
  accessRequest++

  window.removeEventListener(
    'storage',
    handleStorageChange
  )
})
</script>

<template>
  <div
    class="min-h-screen bg-stone-50 text-stone-900"
    :class="table && count ? 'pb-28' : ''"
  >

    <AppHeader
      mode="menu"
      :menu-slug="restaurant?.slug ?? ''"
      :can-edit="canEdit"
    />

    <main class="mx-auto max-w-5xl px-5 py-8">

      <p
        v-if="loading"
        class="text-center text-stone-500"
      >
        Učitavanje jelovnika...
      </p>

      <p
        v-else-if="error"
        class="text-center text-red-600"
      >
        {{ error }}
      </p>

      <template v-else-if="restaurant">

        <!-- NASLOV RESTORANA -->

        <section
          class="rounded-3xl bg-orange-50 px-6 py-10 sm:px-10"
        >

          <div
            class="flex flex-wrap items-center justify-between gap-3"
          >

            <p
              class="text-sm font-semibold uppercase tracking-widest text-orange-600"
            >
              Dobrodošli
            </p>

            <span
              v-if="table"
              class="rounded-full bg-orange-500 px-4 py-2 text-sm font-bold text-white"
            >
              Stol {{ table.table_number }}
            </span>

          </div>

          <h2 class="mt-2 text-3xl font-bold sm:text-5xl">
            {{ restaurant.name }}
          </h2>

          <p class="mt-4 max-w-xl text-stone-600">
            {{ restaurant.description }}
          </p>

          <p
            v-if="table"
            class="mt-4 text-sm text-orange-800"
          >
            Odaberite proizvode i naručite direktno sa stola.
          </p>

        </section>

        <!-- QR GREŠKA -->

        <p
          v-if="tableError"
          role="alert"
          class="mt-4 rounded-xl bg-red-50 p-4 text-sm text-red-700"
        >
          {{ tableError }}
          Jelovnik možete pregledavati bez naručivanja.
        </p>

        <!-- MOJE NARUDŽBE -->

        <section
          v-if="table"
          class="mt-5"
        >

          <button
            type="button"
            @click="openGuestOrders"
            :disabled="submitting"
            class="flex w-full items-center justify-between gap-4 rounded-2xl border border-orange-200 bg-white p-5 text-left shadow-sm transition hover:bg-orange-50 disabled:opacity-50"
          >

            <div class="flex items-center gap-4">

              <div
                class="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-orange-100 text-2xl"
              >
                📋
              </div>

              <div>

                <h3 class="font-bold text-stone-900">
                  Moje narudžbe
                </h3>

                <p class="mt-1 text-xs text-stone-500">
                  Pratite status svojih narudžbi
                </p>

              </div>

            </div>

            <div class="flex items-center gap-3">

              <span
                v-if="guestOrders.length"
                class="rounded-full bg-orange-500 px-3 py-1 text-sm font-bold text-white"
              >
                {{ guestOrders.length }}
              </span>

              <span class="text-xl text-orange-600">
                ›
              </span>

            </div>

          </button>

        </section>

        <!-- UPOZORENJE O POHRANI -->

        <p
          v-if="storageWarning"
          role="alert"
          class="mt-4 rounded-xl bg-amber-50 p-4 text-sm text-amber-800"
        >
          {{ storageWarning }}
        </p>

        <!-- POTVRDA NARUDŽBE -->

        <section
          v-if="receipt"
          role="status"
          class="mt-5 rounded-2xl border border-green-200 bg-green-50 p-5 text-green-800"
        >

          <h3 class="font-bold">
            Narudžba #{{ receipt.id }} je zaprimljena!
          </h3>

          <p class="mt-1 text-sm">
            Stol {{ receipt.table_number }}
            ·
            {{ formatPrice(receipt.total_price) }}.
          </p>

          <button
            v-if="receipt.tracking_token"
            @click="openGuestOrders"
            class="mt-3 text-sm font-semibold underline"
          >
            Prati narudžbu
          </button>

        </section>

        <!-- KATEGORIJE -->

        <nav
          class="my-8 flex gap-3 overflow-x-auto pb-2"
          aria-label="Kategorije jelovnika"
        >

          <button
            @click="activeCategory = 'all'"
            :class="
              activeCategory === 'all'
                ? 'bg-orange-500 text-white'
                : 'border border-stone-200 bg-white text-stone-700'
            "
            class="shrink-0 rounded-full px-5 py-2.5 text-sm font-medium transition"
          >
            Sve
          </button>

          <button
            v-for="category in restaurant.categories"
            :key="category.id"
            @click="activeCategory = category.id"
            :class="
              activeCategory === category.id
                ? 'bg-orange-500 text-white'
                : 'border border-stone-200 bg-white text-stone-700'
            "
            class="shrink-0 rounded-full px-5 py-2.5 text-sm font-medium transition"
          >
            {{ category.name }}
          </button>

        </nav>

        <!-- PROIZVODI -->

        <section
          v-for="category in visibleCategories"
          :key="category.id"
          class="mb-10"
        >

          <h3 class="mb-5 text-2xl font-bold">
            {{ category.name }}
          </h3>

          <div class="grid gap-4 md:grid-cols-2">

            <article
              v-for="product in category.products"
              :key="product.id"
              class="overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-sm transition hover:shadow-md"
            >

              <div class="flex h-full flex-col sm:flex-row">

                <img
                  v-if="product.image_url"
                  :src="product.image_url"
                  :alt="product.name"
                  loading="lazy"
                  class="h-48 w-full object-cover sm:h-auto sm:w-40"
                />

                <div
                  class="flex flex-1 flex-col justify-between p-5"
                >

                  <div>

                    <h4 class="text-lg font-semibold">
                      {{ product.name }}
                    </h4>

                    <p
                      class="mt-2 text-sm leading-relaxed text-stone-500"
                    >
                      {{ product.description }}
                    </p>

                  </div>

                  <div
                    class="mt-4 flex flex-wrap items-center justify-between gap-3"
                  >

                    <p class="text-lg font-bold text-orange-600">
                      {{ formatPrice(product.price) }}
                    </p>

                    <div
                      v-if="table"
                      class="flex items-center gap-3"
                    >

                      <button
                        v-if="cart[product.id]"
                        :disabled="submitting"
                        @click="changeQuantity(product, -1)"
                        :aria-label="`Ukloni ${product.name}`"
                        class="h-10 w-10 rounded-xl border border-stone-200 text-xl"
                      >
                        −
                      </button>

                      <span
                        v-if="cart[product.id]"
                        class="font-semibold"
                      >
                        {{ cart[product.id] }}
                      </span>

                      <button
                        :disabled="
                          submitting ||
                          cart[product.id] >= 99 ||
                          (!cart[product.id] && cartItems.length >= 50)
                        "
                        @click="changeQuantity(product, 1)"
                        :aria-label="`Dodaj ${product.name}`"
                        class="h-10 w-10 rounded-xl bg-orange-500 text-xl text-white disabled:opacity-40"
                      >
                        +
                      </button>

                    </div>

                  </div>

                </div>

              </div>

            </article>

          </div>

        </section>

      </template>

    </main>

    <footer
      class="border-t border-stone-200 py-6 text-center text-sm text-stone-400"
    >
      Powered by Dineria
    </footer>

    <!-- FIKSNI GUMB KOŠARICE -->

    <div
      v-if="table && count && !cartOpen && !guestOrdersOpen"
      class="fixed inset-x-0 bottom-0 z-30 border-t border-stone-200 bg-white p-4 shadow-lg"
    >

      <button
        @click="cartOpen = true"
        class="mx-auto flex w-full max-w-xl items-center justify-between rounded-xl bg-orange-500 px-5 py-4 font-bold text-white"
      >

        <span>
          Košarica ({{ count }})
        </span>

        <span>
          {{ formatPrice(total) }}
        </span>

      </button>

    </div>

    <!-- MODAL KOŠARICE -->

    <Teleport to="body">

      <div
        v-if="cartOpen && table"
        class="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-0 sm:items-center sm:p-5"
        @click.self="!submitting && (cartOpen = false)"
      >

        <section
          role="dialog"
          aria-modal="true"
          aria-label="Vaša košarica"
          class="flex max-h-[90dvh] w-full max-w-lg flex-col rounded-t-3xl bg-white text-stone-900 shadow-xl sm:rounded-3xl"
        >

          <header
            class="flex items-center justify-between border-b border-stone-200 p-5"
          >

            <div>

              <h2 class="text-xl font-bold">
                Vaša košarica
              </h2>

              <p class="text-sm text-stone-500">
                Stol {{ table.table_number }}
              </p>

            </div>

            <button
              :disabled="submitting"
              @click="cartOpen = false"
              aria-label="Zatvori košaricu"
              class="rounded-xl bg-stone-100 px-4 py-2 text-xl"
            >
              ×
            </button>

          </header>

          <div class="overflow-y-auto p-5">

            <p
              v-if="!count"
              class="text-stone-500"
            >
              Košarica je prazna.
            </p>

            <div
              v-for="product in cartItems"
              :key="product.id"
              class="flex flex-wrap items-center justify-between gap-3 border-b border-stone-100 py-4"
            >

              <div>

                <p class="font-semibold">
                  {{ product.name }}
                </p>

                <p class="text-sm text-stone-500">
                  {{
                    formatPrice(
                      Number(product.price) * product.quantity
                    )
                  }}
                </p>

              </div>

              <div class="flex items-center gap-3">

                <button
                  :disabled="submitting"
                  @click="changeQuantity(product, -1)"
                  class="h-10 w-10 rounded-xl border"
                >
                  −
                </button>

                <span>
                  {{ product.quantity }}
                </span>

                <button
                  :disabled="
                    submitting ||
                    product.quantity >= 99
                  "
                  @click="changeQuantity(product, 1)"
                  class="h-10 w-10 rounded-xl bg-orange-500 text-white disabled:opacity-40"
                >
                  +
                </button>

              </div>

            </div>

          </div>

          <div class="border-t border-stone-200 p-5">

            <div
              class="mb-3 flex justify-between text-lg font-bold"
            >
              <span>Ukupno (procjena)</span>

              <span>
                {{ formatPrice(total) }}
              </span>
            </div>

            <p
              v-if="orderError"
              role="alert"
              class="mb-3 text-sm text-red-600"
            >
              {{ orderError }}
            </p>

            <button
              :disabled="submitting || !count"
              @click="submitOrder"
              class="w-full rounded-xl bg-orange-500 px-5 py-4 font-bold text-white disabled:opacity-50"
            >
              {{
                submitting
                  ? 'Slanje narudžbe...'
                  : 'Pošalji narudžbu'
              }}
            </button>

          </div>

        </section>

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
