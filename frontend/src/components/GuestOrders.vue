<script setup>
import {
  ref,
  computed,
  watch,
  onMounted,
  onUnmounted
} from 'vue'

import { API_URL } from '../services/api'

const props = defineProps({
  entries: {
    type: Array,
    default: () => []
  }
})

const emit = defineEmits(['close', 'forget'])

const orders = ref({})
const failedIds = ref([])
const loading = ref(true)
const refreshing = ref(false)
const activeFilter = ref('all')
const lastUpdated = ref(null)

let interval = null
let requestVersion = 0
let disposed = false

const steps = [
  {
    status: 'pending',
    label: 'Zaprimljena'
  },
  {
    status: 'accepted',
    label: 'Prihvaćena'
  },
  {
    status: 'preparing',
    label: 'U pripremi'
  },
  {
    status: 'ready',
    label: 'Spremna'
  },
  {
    status: 'served',
    label: 'Poslužena'
  }
]

const statusInfo = {
  pending: {
    icon: '📋',
    title: 'Narudžba je zaprimljena',
    description: 'Pričekajte potvrdu osoblja.',
    color: 'bg-orange-50 text-orange-800'
  },
  accepted: {
    icon: '✓',
    title: 'Narudžba je prihvaćena',
    description: 'Restoran je potvrdio vašu narudžbu.',
    color: 'bg-blue-50 text-blue-800'
  },
  preparing: {
    icon: '👨‍🍳',
    title: 'Vaša narudžba je u pripremi',
    description: 'Kuhinja priprema vašu narudžbu.',
    color: 'bg-amber-50 text-amber-800'
  },
  ready: {
    icon: '🍽️',
    title: 'Narudžba je spremna',
    description: 'Vaša narudžba čeka posluživanje.',
    color: 'bg-green-50 text-green-800'
  },
  served: {
    icon: '✓',
    title: 'Narudžba je poslužena',
    description: 'Hvala vam i dobar tek!',
    color: 'bg-green-50 text-green-800'
  },
  cancelled: {
    icon: '×',
    title: 'Narudžba je otkazana',
    description: 'Za više informacija obratite se osoblju restorana.',
    color: 'bg-red-50 text-red-800'
  }
}

function getStatusInfo(status) {
  return statusInfo[status] ?? statusInfo.pending
}

function isFinished(order) {
  return ['served', 'cancelled'].includes(order.status)
}

function currentStep(status) {
  return steps.findIndex(step => step.status === status)
}

function formatPrice(price) {
  return new Intl.NumberFormat('hr-HR', {
    style: 'currency',
    currency: 'EUR'
  }).format(Number(price))
}

function formatTime(date) {
  if (!date) return ''

  return new Intl.DateTimeFormat('hr-HR', {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  }).format(new Date(date))
}

const allOrders = computed(() => {
  return props.entries
    .map(entry => orders.value[entry.id])
    .filter(Boolean)
    .sort((a, b) => b.id - a.id)
})

const activeCount = computed(() => {
  return allOrders.value.filter(
    order => !isFinished(order)
  ).length
})

const finishedCount = computed(() => {
  return allOrders.value.filter(isFinished).length
})

const filteredOrders = computed(() => {
  if (activeFilter.value === 'active') {
    return allOrders.value.filter(
      order => !isFinished(order)
    )
  }

  if (activeFilter.value === 'finished') {
    return allOrders.value.filter(isFinished)
  }

  return allOrders.value
})

async function fetchOrder(entry) {
  const response = await fetch(
    `${API_URL}/api/orders/${entry.id}/track`,
    {
      method: 'POST',
      cache: 'no-store',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        tracking_token: entry.tracking_token
      })
    }
  )

  if (!response.ok) {
    throw new Error('Narudžba nije dostupna.')
  }

  return await response.json()
}

async function refreshOrders(force = false) {
  if (disposed || (refreshing.value && !force)) {
    return
  }

  const version = ++requestVersion

  refreshing.value = true

  const entries = [...props.entries]

  const entriesToFetch = entries.filter(entry => {
    const existing = orders.value[entry.id]

    return force || !existing || !isFinished(existing)
  })

  try {
    const nextOrders = { ...orders.value }
    const failures = []

    // Dohvaćamo najviše pet narudžbi istovremeno.
    for (let i = 0; i < entriesToFetch.length; i += 5) {
      const batch = entriesToFetch.slice(i, i + 5)

      const results = await Promise.allSettled(
        batch.map(fetchOrder)
      )

      if (disposed || version !== requestVersion) {
        return
      }

      results.forEach((result, index) => {
        const entry = batch[index]

        if (result.status === 'fulfilled') {
          nextOrders[entry.id] = result.value
        } else {
          failures.push(entry.id)
        }
      })
    }

    if (disposed || version !== requestVersion) {
      return
    }

    const validIds = new Set(
      entries.map(entry => String(entry.id))
    )

    for (const id of Object.keys(nextOrders)) {
      if (!validIds.has(id)) {
        delete nextOrders[id]
      }
    }

    orders.value = nextOrders
    failedIds.value = failures

    if (
      entriesToFetch.length > 0 &&
      failures.length === 0
    ) {
      lastUpdated.value = new Date()
    }

  } finally {
    if (!disposed && version === requestVersion) {
      refreshing.value = false
      loading.value = false
    }
  }
}

function forgetOrder(order) {
  const confirmed = window.confirm(
    `Želite li ukloniti narudžbu #${order.id} iz svojeg preglednika?`
  )

  if (confirmed) {
    emit('forget', order.id)
  }
}

function handleKeydown(event) {
  if (event.key === 'Escape') {
    emit('close')
  }
}

watch(
  () => props.entries,
  () => refreshOrders(true),
  { deep: true }
)

onMounted(() => {
  refreshOrders(true)

  interval = window.setInterval(() => {
    refreshOrders()
  }, 5000)

  window.addEventListener(
    'keydown',
    handleKeydown
  )
})

onUnmounted(() => {
  disposed = true
  requestVersion++

  if (interval !== null) {
    window.clearInterval(interval)
  }

  window.removeEventListener(
    'keydown',
    handleKeydown
  )
})
</script>

<template>
  <Teleport to="body">

    <div
      class="fixed inset-0 z-[60] flex items-end justify-center bg-black/50 sm:items-center sm:p-5"
      @click.self="emit('close')"
    >

      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="guest-orders-title"
        class="flex max-h-[92dvh] w-full max-w-2xl flex-col overflow-hidden rounded-t-3xl bg-stone-50 text-stone-900 shadow-xl sm:rounded-3xl"
      >

        <!-- ZAGLAVLJE -->

        <header
          class="flex items-start justify-between gap-4 border-b border-stone-200 bg-white p-5 sm:p-6"
        >
          <div>
            <p class="mb-1 text-xs font-bold uppercase tracking-widest text-orange-600">
              Dineria
            </p>

            <h2
              id="guest-orders-title"
              class="text-2xl font-bold"
            >
              Moje narudžbe
            </h2>

            <p class="mt-1 text-sm text-stone-500">
              Pratite status svojih narudžbi.
            </p>
          </div>

          <button
            type="button"
            @click="emit('close')"
            aria-label="Zatvori narudžbe"
            class="rounded-xl bg-stone-100 px-4 py-2 text-xl hover:bg-stone-200"
          >
            ×
          </button>
        </header>

        <!-- FILTERI -->

        <div class="border-b border-stone-200 bg-white px-5 py-4">

          <div class="flex gap-2 overflow-x-auto">

            <button
              @click="activeFilter = 'all'"
              :class="[
                'shrink-0 rounded-xl px-4 py-2 text-sm font-semibold',
                activeFilter === 'all'
                  ? 'bg-orange-500 text-white'
                  : 'bg-stone-100 text-stone-600'
              ]"
            >
              Sve ({{ allOrders.length }})
            </button>

            <button
              @click="activeFilter = 'active'"
              :class="[
                'shrink-0 rounded-xl px-4 py-2 text-sm font-semibold',
                activeFilter === 'active'
                  ? 'bg-orange-500 text-white'
                  : 'bg-stone-100 text-stone-600'
              ]"
            >
              Aktivne ({{ activeCount }})
            </button>

            <button
              @click="activeFilter = 'finished'"
              :class="[
                'shrink-0 rounded-xl px-4 py-2 text-sm font-semibold',
                activeFilter === 'finished'
                  ? 'bg-orange-500 text-white'
                  : 'bg-stone-100 text-stone-600'
              ]"
            >
              Završene ({{ finishedCount }})
            </button>

          </div>

        </div>

        <!-- SADRŽAJ -->

        <div class="min-h-0 flex-1 overflow-y-auto p-5 sm:p-6">

          <div
            v-if="failedIds.length"
            role="alert"
            class="mb-4 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
          >
            <p class="font-semibold">
              Neke narudžbe nije moguće osvježiti.
            </p>

            <p class="mt-1">
              Prikazani su posljednji dostupni podaci.
              Pokušat ćemo ponovno.
            </p>

            <div
              v-for="id in failedIds"
              :key="id"
              class="mt-3 flex items-center justify-between gap-3"
            >
              <span>Narudžba #{{ id }}</span>

              <button
                @click="forgetOrder({ id })"
                class="text-xs font-semibold underline"
              >
                Ukloni iz preglednika
              </button>
            </div>
          </div>

          <!-- UČITAVANJE -->

          <div
            v-if="loading"
            class="py-12 text-center"
          >
            <div
              class="mx-auto mb-4 h-8 w-8 animate-spin rounded-full border-4 border-stone-200 border-t-orange-500"
            ></div>

            <p class="text-sm text-stone-500">
              Učitavanje narudžbi...
            </p>
          </div>

          <!-- PRAZAN POPIS -->

          <div
            v-else-if="filteredOrders.length === 0"
            class="py-12 text-center"
          >
            <div
              class="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-orange-100 text-3xl"
            >
              🍽️
            </div>

            <h3 class="text-xl font-bold">
              {{
                failedIds.length
                  ? 'Narudžbe nisu dostupne'
                  : 'Nema narudžbi za prikaz'
              }}
            </h3>

            <p class="mt-2 text-sm text-stone-500">
              {{
                failedIds.length
                  ? 'Pokušajte ponovno osvježiti popis.'
                  : 'Vaše narudžbe prikazat će se ovdje.'
              }}
            </p>

            <button
              @click="emit('close')"
              class="mt-6 rounded-xl bg-orange-500 px-5 py-3 text-sm font-semibold text-white"
            >
              Nastavi pregledavati jelovnik
            </button>
          </div>

          <!-- NARUDŽBE -->

          <div v-else class="space-y-5">

            <article
              v-for="order in filteredOrders"
              :key="order.id"
              class="overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-sm"
            >

              <div
                class="flex items-start justify-between gap-3 p-5"
              >
                <div>
                  <h3 class="text-lg font-bold">
                    Narudžba #{{ order.id }}
                  </h3>

                  <p class="mt-1 text-xs text-stone-500">
                    Stol {{ order.table_number }}
                    ·
                    {{ formatTime(order.created_at) }}
                  </p>
                </div>

                <button
                  v-if="isFinished(order)"
                  @click="forgetOrder(order)"
                  class="text-xs font-medium text-stone-400 hover:text-red-600"
                >
                  Ukloni
                </button>
              </div>

              <!-- TRENUTAČNI STATUS -->

              <div
                :class="[
                  'mx-5 rounded-2xl p-5 text-center',
                  getStatusInfo(order.status).color
                ]"
                role="status"
              >

                <div class="mb-3 text-4xl font-bold">
                  {{ getStatusInfo(order.status).icon }}
                </div>

                <h4 class="text-lg font-bold">
                  {{ getStatusInfo(order.status).title }}
                </h4>

                <p class="mt-2 text-sm opacity-80">
                  {{ getStatusInfo(order.status).description }}
                </p>

              </div>

              <!-- NAPREDAK NARUDŽBE -->

              <div
                v-if="order.status !== 'cancelled'"
                class="p-5"
              >

                <div
                  v-for="(step, index) in steps"
                  :key="step.status"
                  class="relative flex items-center gap-3"
                  :class="index < steps.length - 1 ? 'pb-5' : ''"
                >

                  <!-- LINIJA -->

                  <div
                    v-if="index < steps.length - 1"
                    :class="[
                      'absolute bottom-0 left-[15px] top-8 w-0.5',
                      index < currentStep(order.status)
                        ? 'bg-green-500'
                        : 'bg-stone-200'
                    ]"
                  ></div>

                  <!-- KRUG -->

                  <div
                    :class="[
                      'relative z-10 flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-bold',
                      index < currentStep(order.status) ||
                      order.status === 'served'
                        ? 'bg-green-500 text-white'
                        : index === currentStep(order.status)
                          ? 'bg-orange-500 text-white'
                          : 'bg-stone-100 text-stone-400'
                    ]"
                  >
                    {{
                      index < currentStep(order.status) ||
                      order.status === 'served'
                        ? '✓'
                        : index + 1
                    }}
                  </div>

                  <span
                    :class="[
                      'text-sm',
                      index === currentStep(order.status)
                        ? 'font-bold text-orange-600'
                        : index < currentStep(order.status)
                          ? 'font-medium text-stone-700'
                          : 'text-stone-400'
                    ]"
                  >
                    {{ step.label }}
                  </span>

                </div>

              </div>

              <!-- PROIZVODI -->

              <div class="mt-4 border-t border-stone-100 p-5">

                <h4 class="mb-4 text-sm font-bold text-stone-700">
                  Naručeni proizvodi
                </h4>

                <div class="space-y-3">

                  <div
                    v-for="item in order.items"
                    :key="item.id"
                    class="flex items-start justify-between gap-4 text-sm"
                  >

                    <div class="flex min-w-0 items-start gap-3">

                      <span
                        class="shrink-0 font-bold text-orange-600"
                      >
                        {{ item.quantity }}×
                      </span>

                      <span class="break-words">
                        {{ item.product_name }}
                      </span>

                    </div>

                    <span class="shrink-0 font-semibold">
                      {{
                        formatPrice(
                          Number(item.unit_price) * item.quantity
                        )
                      }}
                    </span>

                  </div>

                </div>

              </div>

              <!-- UKUPNA CIJENA -->

              <div
                class="flex items-center justify-between border-t border-stone-100 bg-stone-50 px-5 py-4"
              >
                <span class="font-semibold text-stone-600">
                  Ukupno
                </span>

                <span class="text-xl font-bold">
                  {{ formatPrice(order.total_price) }}
                </span>
              </div>

            </article>

          </div>

        </div>

        <!-- PODNOŽJE -->

        <footer
          class="border-t border-stone-200 bg-white p-5"
        >

          <div
            class="mb-4 flex flex-wrap items-center justify-between gap-2"
          >

            <div class="flex items-center gap-2">

              <span
                :class="[
                  'h-2 w-2 rounded-full',
                  failedIds.length
                    ? 'bg-red-500'
                    : 'bg-green-500'
                ]"
              ></span>

              <span class="text-xs text-stone-500">
                {{
                  failedIds.length
                    ? 'Otežano osvježavanje'
                    : 'Automatsko praćenje statusa'
                }}
              </span>

            </div>

            <button
              @click="refreshOrders(true)"
              :disabled="refreshing"
              class="text-xs font-semibold text-orange-600 disabled:opacity-50"
            >
              {{
                refreshing
                  ? 'Osvježavanje...'
                  : '↻ Osvježi'
              }}
            </button>

          </div>

          <p
            v-if="lastUpdated"
            class="mb-3 text-xs text-stone-400"
          >
            Zadnje osvježavanje:
            {{ formatTime(lastUpdated) }}
          </p>

          <button
            @click="emit('close')"
            class="w-full rounded-xl bg-orange-500 px-5 py-3 font-semibold text-white hover:bg-orange-600"
          >
            Povratak na jelovnik
          </button>

        </footer>

      </section>

    </div>

  </Teleport>
</template>