<script setup>
import {
  ref,
  computed,
  onMounted,
  onUnmounted
} from 'vue'

import { apiFetch } from '../services/api'
import AppHeader from '../components/AppHeader.vue'

// RESTORANI

const restaurants = ref([])
const selectedRestaurantSlug = ref(
  sessionStorage.getItem('dineria-selected-restaurant') || ''
)

const selectedRestaurant = computed(() => {
  return restaurants.value.find(
    restaurant => restaurant.slug === selectedRestaurantSlug.value
  ) ?? null
})

// NARUDŽBE

const orders = ref([])
const loading = ref(true)
const refreshing = ref(false)
const error = ref('')
const actionError = ref('')
const connected = ref(false)
const lastUpdated = ref(null)

const activeFilter = ref('all')
const updatingOrderId = ref(null)
const currentTime = ref(Date.now())

let pollingInterval = null
let clockInterval = null
let requestVersion = 0
let disposed = false

// ZVUČNE OBAVIJESTI

const soundEnabled = ref(false)

let audioContext = null
let knownOrderIds = new Set()
let initialOrdersLoaded = false

async function toggleSound() {
  if (soundEnabled.value) {
    soundEnabled.value = false
    return
  }

  try {
    const AudioContextClass =
      window.AudioContext || window.webkitAudioContext

    if (!AudioContextClass) {
      throw new Error('Zvuk nije podržan.')
    }

    if (!audioContext) {
      audioContext = new AudioContextClass()
    }

    await audioContext.resume()

    soundEnabled.value = true
    playNotification()
  } catch {
    soundEnabled.value = false

    window.alert(
      'Nije moguće aktivirati zvučne obavijesti.'
    )
  }
}

function playNotification() {
  if (
    !soundEnabled.value ||
    !audioContext ||
    audioContext.state !== 'running'
  ) {
    return
  }

  const start = audioContext.currentTime

  const frequencies = [660, 880, 1040]

  frequencies.forEach((frequency, index) => {
    const oscillator = audioContext.createOscillator()
    const gain = audioContext.createGain()

    const noteStart = start + index * 0.18

    oscillator.type = 'sine'
    oscillator.frequency.value = frequency

    gain.gain.setValueAtTime(0.001, noteStart)

    gain.gain.exponentialRampToValueAtTime(
      0.2,
      noteStart + 0.02
    )

    gain.gain.exponentialRampToValueAtTime(
      0.001,
      noteStart + 0.16
    )

    oscillator.connect(gain)
    gain.connect(audioContext.destination)

    oscillator.start(noteStart)
    oscillator.stop(noteStart + 0.18)
  })
}

// STATUSI NARUDŽBI

const statusLabels = {
  pending: 'Nova narudžba',
  accepted: 'Prihvaćena',
  preparing: 'U pripremi',
  ready: 'Spremna',
  served: 'Poslužena',
  cancelled: 'Otkazana'
}

const statusClasses = {
  pending: 'bg-orange-100 text-orange-700',
  accepted: 'bg-blue-100 text-blue-700',
  preparing: 'bg-amber-100 text-amber-700',
  ready: 'bg-green-100 text-green-700',
  served: 'bg-stone-100 text-stone-600',
  cancelled: 'bg-red-100 text-red-700'
}

const borderClasses = {
  pending: 'border-t-orange-500',
  accepted: 'border-t-blue-500',
  preparing: 'border-t-amber-500',
  ready: 'border-t-green-500',
  served: 'border-t-stone-400',
  cancelled: 'border-t-red-500'
}

const nextStatuses = {
  pending: 'accepted',
  accepted: 'preparing',
  preparing: 'ready',
  ready: 'served'
}

const actionLabels = {
  pending: 'Prihvati narudžbu',
  accepted: 'Započni pripremu',
  preparing: 'Označi kao spremno',
  ready: 'Označi kao posluženo'
}

function isFinished(order) {
  return ['served', 'cancelled'].includes(order.status)
}

// STATISTIKA

const pendingCount = computed(() => {
  return orders.value.filter(
    order => order.status === 'pending'
  ).length
})

const preparingCount = computed(() => {
  return orders.value.filter(
    order =>
      order.status === 'accepted' ||
      order.status === 'preparing'
  ).length
})

const readyCount = computed(() => {
  return orders.value.filter(
    order => order.status === 'ready'
  ).length
})

const activeCount = computed(() => {
  return orders.value.filter(
    order => !isFinished(order)
  ).length
})

const historyCount = computed(() => {
  return orders.value.filter(isFinished).length
})

// FILTERI

const filters = computed(() => [
  {
    value: 'all',
    label: 'Aktivne',
    count: activeCount.value
  },
  {
    value: 'pending',
    label: 'Nove',
    count: pendingCount.value
  },
  {
    value: 'preparing',
    label: 'U pripremi',
    count: preparingCount.value
  },
  {
    value: 'ready',
    label: 'Spremne',
    count: readyCount.value
  },
  {
    value: 'history',
    label: 'Povijest',
    count: historyCount.value
  }
])

const filteredOrders = computed(() => {
  let result = [...orders.value]

  switch (activeFilter.value) {
    case 'pending':
      result = result.filter(
        order => order.status === 'pending'
      )
      break

    case 'preparing':
      result = result.filter(
        order =>
          order.status === 'accepted' ||
          order.status === 'preparing'
      )
      break

    case 'ready':
      result = result.filter(
        order => order.status === 'ready'
      )
      break

    case 'history':
      result = result.filter(isFinished)
      break

    default:
      result = result.filter(
        order => !isFinished(order)
      )
  }

  // Povijest: najnovije narudžbe prve.
  if (activeFilter.value === 'history') {
    return result.sort(
      (a, b) =>
        new Date(b.created_at) - new Date(a.created_at)
    )
  }

  // Aktivne narudžbe: najstarije prve.
  return result.sort(
    (a, b) =>
      new Date(a.created_at) - new Date(b.created_at)
  )
})

// FORMATIRANJE

function formatPrice(price) {
  return new Intl.NumberFormat('hr-HR', {
    style: 'currency',
    currency: 'EUR'
  }).format(Number(price))
}

function formatTime(date) {
  if (!date) return ''

  return new Intl.DateTimeFormat('hr-HR', {
    hour: '2-digit',
    minute: '2-digit'
  }).format(new Date(date))
}

function formatDateTime(date) {
  if (!date) return ''

  return new Intl.DateTimeFormat('hr-HR', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  }).format(new Date(date))
}

function elapsedTime(date) {
  const timestamp = new Date(date).getTime()

  if (!Number.isFinite(timestamp)) {
    return ''
  }

  const seconds = Math.max(
    0,
    Math.floor((currentTime.value - timestamp) / 1000)
  )

  if (seconds < 60) {
    return 'Upravo sada'
  }

  const minutes = Math.floor(seconds / 60)

  if (minutes < 60) {
    return `Prije ${minutes} min`
  }

  const hours = Math.floor(minutes / 60)
  const remainingMinutes = minutes % 60

  return `Prije ${hours} h ${remainingMinutes} min`
}

function isWaitingLong(order) {
  if (order.status !== 'pending') {
    return false
  }

  const minutes =
    (currentTime.value - new Date(order.created_at).getTime())
    / 60000

  return minutes >= 5
}

// API GREŠKE

async function getErrorMessage(response, fallback) {
  try {
    const body = await response.json()

    if (typeof body.detail === 'string') {
      return body.detail
    }
  } catch {
    // Odgovor ne sadrži JSON.
  }

  return fallback
}

// DOHVAĆANJE RESTORANA

async function loadRestaurants() {
  loading.value = true
  error.value = ''

  try {
    const response = await apiFetch(
      '/api/my/restaurants'
    )

    if (!response.ok) {
      throw new Error(
        await getErrorMessage(
          response,
          'Nije moguće dohvatiti restorane.'
        )
      )
    }

    const data = await response.json()

    if (disposed) return

    restaurants.value = data

    if (restaurants.value.length === 0) {
      selectedRestaurantSlug.value = ''

      sessionStorage.removeItem(
        'dineria-selected-restaurant'
      )

      return
    }

    const restaurant = restaurants.value.find(
      item => item.slug === selectedRestaurantSlug.value
    ) ?? restaurants.value[0]

    selectedRestaurantSlug.value = restaurant.slug

    sessionStorage.setItem(
      'dineria-selected-restaurant',
      restaurant.slug
    )

    await loadOrders()

  } catch (err) {
    if (!disposed) {
      error.value =
        err.message || 'Dogodila se greška.'
    }
  } finally {
    if (!disposed) {
      loading.value = false
    }
  }
}

// DOHVAĆANJE NARUDŽBI

async function loadOrders({ force = false } = {}) {
  if (
    disposed ||
    !selectedRestaurant.value ||
    updatingOrderId.value !== null
  ) {
    return
  }

  if (refreshing.value && !force) {
    return
  }

  const version = ++requestVersion
  const restaurantId = selectedRestaurant.value.id

  refreshing.value = true

  try {
    const response = await apiFetch(
      `/api/restaurants/${restaurantId}/orders`
    )

    if (!response.ok) {
      throw new Error(
        await getErrorMessage(
          response,
          'Nije moguće dohvatiti narudžbe.'
        )
      )
    }

    const data = await response.json()

    if (
      disposed ||
      version !== requestVersion ||
      selectedRestaurant.value?.id !== restaurantId
    ) {
      return
    }

    if (!Array.isArray(data)) {
      throw new Error(
        'Backend je vratio neispravan popis narudžbi.'
      )
    }

    // Provjeravamo postoje li nove narudžbe
    // koje prethodno nismo dohvatili.

    const newOrders = data.filter(
      order =>
        order.status === 'pending' &&
        !knownOrderIds.has(order.id)
    )

    if (
      initialOrdersLoaded &&
      newOrders.length > 0
    ) {
      playNotification()
    }

    data.forEach(order => {
      knownOrderIds.add(order.id)
    })

    initialOrdersLoaded = true

    orders.value = data
    connected.value = true
    lastUpdated.value = new Date()
    error.value = ''

  } catch (err) {
    if (
      !disposed &&
      version === requestVersion
    ) {
      connected.value = false

      error.value =
        err.message ||
        'Veza s backendom nije dostupna.'
    }
  } finally {
    if (
      !disposed &&
      version === requestVersion
    ) {
      refreshing.value = false
    }
  }
}

// PROMJENA RESTORANA

async function changeRestaurant(event) {
  const slug = event.target.value

  if (
    !slug ||
    slug === selectedRestaurantSlug.value ||
    updatingOrderId.value !== null
  ) {
    return
  }

  // Poništavamo prethodni zahtjev kako se narudžbe
  // starog restorana ne bi prikazale u novom.

  requestVersion++

  selectedRestaurantSlug.value = slug

  sessionStorage.setItem(
    'dineria-selected-restaurant',
    slug
  )

  orders.value = []
  knownOrderIds = new Set()
  initialOrdersLoaded = false

  connected.value = false
  refreshing.value = false
  lastUpdated.value = null

  error.value = ''
  actionError.value = ''

  activeFilter.value = 'all'
  loading.value = true

  const currentSlug = slug

  try {
    await loadOrders({ force: true })
  } finally {
    if (
      !disposed &&
      selectedRestaurantSlug.value === currentSlug
    ) {
      loading.value = false
    }
  }
}

// PROMJENA STATUSA

async function updateOrderStatus(order, status) {
  if (
    updatingOrderId.value !== null ||
    disposed
  ) {
    return
  }

  const restaurantId = selectedRestaurant.value?.id

  if (
    !restaurantId ||
    order.restaurant_id !== restaurantId
  ) {
    return
  }

  updatingOrderId.value = order.id
  actionError.value = ''

  // Zaustavljamo primjenu rezultata starog GET zahtjeva.

  requestVersion++
  refreshing.value = false

  try {
    const response = await apiFetch(
      `/api/orders/${order.id}/status`,
      {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          status
        })
      }
    )

    if (!response.ok) {
      throw new Error(
        await getErrorMessage(
          response,
          'Promjena statusa nije uspjela.'
        )
      )
    }

    const updatedOrder = await response.json()

    if (
      disposed ||
      selectedRestaurant.value?.id !== restaurantId
    ) {
      return
    }

    orders.value = orders.value.map(item =>
      item.id === updatedOrder.id
        ? updatedOrder
        : item
    )

  } catch (err) {
    if (!disposed) {
      actionError.value =
        err.message ||
        'Promjena statusa nije uspjela.'
    }
  } finally {
    updatingOrderId.value = null

    if (!disposed) {
      await loadOrders({ force: true })
    }
  }
}

function advanceOrder(order) {
  const nextStatus = nextStatuses[order.status]

  if (!nextStatus) return

  updateOrderStatus(order, nextStatus)
}

function cancelOrder(order) {
  const confirmed = window.confirm(
    `Želiš li otkazati narudžbu #${order.id} za stol ${order.table_number}?`
  )

  if (!confirmed) return

  updateOrderStatus(order, 'cancelled')
}

async function refreshPage() {
  if (!selectedRestaurant.value) {
    await loadRestaurants()
  } else {
    await loadOrders({ force: true })
  }
}

// AUTOMATSKO OSVJEŽAVANJE

onMounted(async () => {
  await loadRestaurants()

  if (disposed) return

  pollingInterval = window.setInterval(() => {
    loadOrders()
  }, 5000)

  clockInterval = window.setInterval(() => {
    currentTime.value = Date.now()
  }, 1000)
})

onUnmounted(() => {
  disposed = true
  requestVersion++

  if (pollingInterval !== null) {
    window.clearInterval(pollingInterval)
  }

  if (clockInterval !== null) {
    window.clearInterval(clockInterval)
  }

  if (audioContext) {
    audioContext.close().catch(() => {})
  }
})
</script>

<template>
  <div class="min-h-screen bg-stone-50 text-stone-900">

    <AppHeader
      mode="orders"
      :menu-slug="selectedRestaurantSlug"
    />

    <main class="mx-auto max-w-7xl px-5 py-8 sm:py-10">

      <!-- NASLOV -->

      <div
        class="mb-8 flex flex-wrap items-start justify-between gap-5"
      >
        <div>
          <p
            class="mb-2 text-sm font-semibold tracking-wide text-orange-600"
          >
            ORDER MANAGEMENT
          </p>

          <h1 class="text-3xl font-bold sm:text-4xl">
            Narudžbe
          </h1>

          <p class="mt-2 text-sm text-stone-500">
            Prati i upravljaj narudžbama svojeg restorana.
          </p>
        </div>

        <div class="flex flex-wrap items-center gap-3">

          <!-- ZVUK -->

          <button
            type="button"
            @click="toggleSound"
            :class="[
              'rounded-xl border px-4 py-3 text-sm font-semibold transition',
              soundEnabled
                ? 'border-green-200 bg-green-50 text-green-700'
                : 'border-stone-200 bg-white text-stone-600 hover:bg-stone-100'
            ]"
          >
            {{
              soundEnabled
                ? '🔔 Zvuk uključen'
                : '🔕 Uključi zvuk'
            }}
          </button>

          <!-- OSVJEŽAVANJE -->

          <button
            type="button"
            @click="refreshPage"
            :disabled="
              refreshing ||
              loading ||
              updatingOrderId !== null
            "
            class="rounded-xl border border-stone-200 bg-white px-4 py-3 text-sm font-semibold text-stone-700 transition hover:bg-stone-100 disabled:opacity-50"
          >
            {{
              refreshing
                ? 'Osvježavanje...'
                : '↻ Osvježi'
            }}
          </button>

        </div>
      </div>

      <!-- ODABIR RESTORANA -->

      <section
        v-if="restaurants.length > 0"
        class="mb-6 rounded-2xl border border-stone-200 bg-white p-5"
      >
        <div
          class="flex flex-wrap items-center justify-between gap-5"
        >
          <div class="w-full sm:max-w-sm">

            <label
              for="orders-restaurant-selector"
              class="mb-2 block text-sm font-semibold text-stone-700"
            >
              Odabrani restoran
            </label>

            <select
              id="orders-restaurant-selector"
              :value="selectedRestaurantSlug"
              @change="changeRestaurant"
              :disabled="
                loading ||
                updatingOrderId !== null
              "
              class="w-full rounded-xl border border-stone-200 bg-white px-4 py-3 outline-none focus:border-orange-500 disabled:opacity-50"
            >
              <option
                v-for="restaurant in restaurants"
                :key="restaurant.id"
                :value="restaurant.slug"
              >
                {{ restaurant.name }}
              </option>
            </select>

          </div>

          <!-- STATUS VEZE -->

          <div class="sm:text-right">

            <div
              class="flex items-center gap-2 sm:justify-end"
            >
              <span
                :class="[
                  'h-2.5 w-2.5 rounded-full',
                  connected
                    ? 'bg-green-500'
                    : 'bg-red-500'
                ]"
              ></span>

              <span
                :class="[
                  'text-sm font-semibold',
                  connected
                    ? 'text-green-700'
                    : 'text-red-600'
                ]"
              >
                {{
                  connected
                    ? 'Povezano'
                    : loading
                      ? 'Povezivanje...'
                      : 'Veza nije dostupna'
                }}
              </span>
            </div>

            <p class="mt-2 text-xs text-stone-400">
              Automatsko osvježavanje svakih 5 sekundi
            </p>

            <p
              v-if="lastUpdated"
              class="mt-1 text-xs text-stone-400"
            >
              Zadnje osvježavanje:
              {{ formatTime(lastUpdated) }}
            </p>

          </div>
        </div>
      </section>

      <!-- GREŠKE -->

      <div
        v-if="error"
        role="alert"
        class="mb-6 rounded-2xl border border-red-200 bg-red-50 p-5 text-sm text-red-700"
      >
        <p class="font-semibold">
          {{ error }}
        </p>

        <p
          v-if="orders.length > 0"
          class="mt-2"
        >
          Prikazani su posljednji uspješno dohvaćeni podaci.
        </p>
      </div>

      <div
        v-if="actionError"
        role="alert"
        class="mb-6 flex items-start justify-between gap-4 rounded-2xl border border-red-200 bg-red-50 p-5 text-sm text-red-700"
      >
        <p>{{ actionError }}</p>

        <button
          type="button"
          @click="actionError = ''"
          aria-label="Zatvori obavijest"
          class="text-xl leading-none"
        >
          &times;
        </button>
      </div>

      <!-- UČITAVANJE -->

      <div
        v-if="loading"
        class="rounded-2xl border border-stone-200 bg-white p-12 text-center"
      >
        <div
          class="mx-auto mb-4 h-8 w-8 animate-spin rounded-full border-4 border-stone-200 border-t-orange-500"
        ></div>

        <p class="text-sm text-stone-500">
          Učitavanje narudžbi...
        </p>
      </div>

      <!-- NEMA RESTORANA -->

      <div
        v-else-if="restaurants.length === 0 && !error"
        class="rounded-2xl border border-stone-200 bg-white p-12 text-center"
      >
        <h2 class="text-xl font-bold">
          Još nemaš restoran
        </h2>

        <p class="mt-2 text-sm text-stone-500">
          Kreiraj restoran kako bi mogao primati narudžbe.
        </p>

        <RouterLink
          to="/admin"
          class="mt-6 inline-block rounded-xl bg-orange-500 px-5 py-3 text-sm font-semibold text-white hover:bg-orange-600"
        >
          Otvori dashboard
        </RouterLink>
      </div>

      <template v-else-if="selectedRestaurant">

        <!-- STATISTIKA -->

        <section
          class="mb-8 grid grid-cols-2 gap-3 lg:grid-cols-4"
        >

          <button
            type="button"
            @click="activeFilter = 'pending'"
            class="rounded-2xl border border-orange-200 bg-white p-5 text-left transition hover:bg-orange-50"
          >
            <p class="text-sm font-medium text-stone-500">
              Nove narudžbe
            </p>

            <p class="mt-2 text-4xl font-bold text-orange-600">
              {{ pendingCount }}
            </p>

            <p class="mt-2 text-xs text-stone-400">
              Čekaju prihvaćanje
            </p>
          </button>

          <button
            type="button"
            @click="activeFilter = 'preparing'"
            class="rounded-2xl border border-amber-200 bg-white p-5 text-left transition hover:bg-amber-50"
          >
            <p class="text-sm font-medium text-stone-500">
              U pripremi
            </p>

            <p class="mt-2 text-4xl font-bold text-amber-600">
              {{ preparingCount }}
            </p>

            <p class="mt-2 text-xs text-stone-400">
              Prihvaćene i u pripremi
            </p>
          </button>

          <button
            type="button"
            @click="activeFilter = 'ready'"
            class="rounded-2xl border border-green-200 bg-white p-5 text-left transition hover:bg-green-50"
          >
            <p class="text-sm font-medium text-stone-500">
              Spremne
            </p>

            <p class="mt-2 text-4xl font-bold text-green-600">
              {{ readyCount }}
            </p>

            <p class="mt-2 text-xs text-stone-400">
              Čekaju posluživanje
            </p>
          </button>

          <button
            type="button"
            @click="activeFilter = 'all'"
            class="rounded-2xl border border-stone-200 bg-white p-5 text-left transition hover:bg-stone-100"
          >
            <p class="text-sm font-medium text-stone-500">
              Ukupno aktivnih
            </p>

            <p class="mt-2 text-4xl font-bold text-stone-900">
              {{ activeCount }}
            </p>

            <p class="mt-2 text-xs text-stone-400">
              Sve nezavršene narudžbe
            </p>
          </button>

        </section>

        <!-- FILTERI -->

        <section class="mb-6">
          <div
            class="flex flex-wrap gap-2 rounded-2xl border border-stone-200 bg-white p-2"
          >
            <button
              v-for="filter in filters"
              :key="filter.value"
              type="button"
              @click="activeFilter = filter.value"
              :class="[
                'flex items-center gap-2 rounded-xl px-4 py-3 text-sm font-semibold transition',
                activeFilter === filter.value
                  ? 'bg-orange-500 text-white'
                  : 'text-stone-600 hover:bg-stone-100'
              ]"
            >
              {{ filter.label }}

              <span
                :class="[
                  'rounded-lg px-2 py-0.5 text-xs',
                  activeFilter === filter.value
                    ? 'bg-white/20 text-white'
                    : 'bg-stone-100 text-stone-500'
                ]"
              >
                {{ filter.count }}
              </span>
            </button>
          </div>
        </section>

        <!-- PRAZAN POPIS -->

        <div
          v-if="filteredOrders.length === 0"
          class="rounded-2xl border border-dashed border-stone-300 bg-white p-12 text-center"
        >
          <div
            class="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-full bg-orange-50 text-3xl"
          >
            {{ activeFilter === 'history' ? '📋' : '🍽️' }}
          </div>

          <h2 class="text-xl font-bold">
            {{
              error
                ? 'Narudžbe nisu dostupne'
                : activeFilter === 'history'
                  ? 'Još nema završenih narudžbi'
                  : 'Nema narudžbi za prikaz'
            }}
          </h2>

          <p class="mt-2 text-sm text-stone-500">
            {{
              error
                ? 'Pokušaj ponovno osvježiti stranicu.'
                : activeFilter === 'history'
                  ? 'Završene i otkazane narudžbe prikazat će se ovdje.'
                  : 'Nove narudžbe pojavit će se automatski.'
            }}
          </p>
        </div>

        <!-- KARTICE NARUDŽBI -->

        <section
          v-else
          class="grid items-start gap-5 md:grid-cols-2 xl:grid-cols-3"
        >
          <article
            v-for="order in filteredOrders"
            :key="order.id"
            :class="[
              'overflow-hidden rounded-2xl border border-stone-200 border-t-4 bg-white shadow-sm',
              borderClasses[order.status] || 'border-t-stone-300'
            ]"
          >

            <!-- ZAGLAVLJE KARTICE -->

            <div class="border-b border-stone-100 p-5">

              <div
                class="flex flex-wrap items-start justify-between gap-3"
              >
                <div>
                  <h2 class="text-2xl font-bold">
                    Stol {{ order.table_number }}
                  </h2>

                  <p class="mt-1 text-xs text-stone-400">
                    Narudžba #{{ order.id }}
                  </p>
                </div>

                <span
                  :class="[
                    'rounded-full px-3 py-1.5 text-xs font-semibold',
                    statusClasses[order.status] || 'bg-stone-100 text-stone-600'
                  ]"
                >
                  {{
                    statusLabels[order.status] ||
                    order.status
                  }}
                </span>
              </div>

              <div
                class="mt-4 flex flex-wrap items-center justify-between gap-2 text-xs"
              >
                <span class="text-stone-500">
                  {{ formatDateTime(order.created_at) }}
                </span>

                <span
                  v-if="!isFinished(order)"
                  :class="[
                    'font-medium',
                    isWaitingLong(order)
                      ? 'text-red-600'
                      : 'text-stone-500'
                  ]"
                >
                  {{ elapsedTime(order.created_at) }}
                </span>
              </div>

              <p
                v-if="isWaitingLong(order)"
                class="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs font-semibold text-red-600"
              >
                Narudžba čeka prihvaćanje dulje od 5 minuta.
              </p>

            </div>

            <!-- PROIZVODI -->

            <div class="space-y-4 p-5">

              <div
                v-for="item in order.items"
                :key="item.id"
                class="flex items-start justify-between gap-4"
              >
                <div class="flex min-w-0 items-start gap-3">

                  <span
                    class="flex h-8 min-w-8 shrink-0 items-center justify-center rounded-lg bg-orange-50 px-2 text-sm font-bold text-orange-700"
                  >
                    {{ item.quantity }}×
                  </span>

                  <div class="min-w-0">
                    <p class="break-words font-semibold text-stone-800">
                      {{ item.product_name }}
                    </p>

                    <p class="mt-1 text-xs text-stone-400">
                      {{ formatPrice(item.unit_price) }} / kom
                    </p>
                  </div>

                </div>

                <span
                  class="shrink-0 text-sm font-semibold text-stone-700"
                >
                  {{
                    formatPrice(
                      Number(item.unit_price) * item.quantity
                    )
                  }}
                </span>
              </div>

            </div>

            <!-- UKUPNA CIJENA -->

            <div
              class="flex items-center justify-between border-t border-stone-100 bg-stone-50 px-5 py-4"
            >
              <span class="text-sm font-semibold text-stone-600">
                Ukupno
              </span>

              <span class="text-xl font-bold text-stone-900">
                {{ formatPrice(order.total_price) }}
              </span>
            </div>

            <!-- AKCIJE -->

            <div
              v-if="!isFinished(order)"
              class="space-y-3 border-t border-stone-100 p-5"
            >

              <button
                v-if="nextStatuses[order.status]"
                type="button"
                @click="advanceOrder(order)"
                :disabled="
                  updatingOrderId !== null ||
                  !connected
                "
                :class="[
                  'w-full rounded-xl px-4 py-3 text-sm font-semibold text-white transition disabled:cursor-not-allowed disabled:opacity-50',
                  order.status === 'ready'
                    ? 'bg-green-600 hover:bg-green-700'
                    : 'bg-orange-500 hover:bg-orange-600'
                ]"
              >
                {{
                  updatingOrderId === order.id
                    ? 'Spremanje...'
                    : actionLabels[order.status]
                }}
              </button>

              <button
                type="button"
                @click="cancelOrder(order)"
                :disabled="
                  updatingOrderId !== null ||
                  !connected
                "
                class="w-full rounded-xl border border-red-200 px-4 py-2.5 text-sm font-semibold text-red-600 transition hover:bg-red-50 disabled:opacity-50"
              >
                Otkaži narudžbu
              </button>

            </div>

            <!-- ZAVRŠENA NARUDŽBA -->

            <div
              v-else
              class="border-t border-stone-100 p-5 text-center"
            >
              <p
                :class="[
                  'text-sm font-semibold',
                  order.status === 'served'
                    ? 'text-green-600'
                    : 'text-red-600'
                ]"
              >
                {{
                  order.status === 'served'
                    ? '✓ Narudžba je poslužena'
                    : 'Narudžba je otkazana'
                }}
              </p>
            </div>

          </article>
        </section>

      </template>

    </main>
  </div>
</template>