<script setup>
import { ref, onMounted } from 'vue'
import QRCode from 'qrcode'
import { apiFetch } from '../services/api'

const props = defineProps({
  restaurantId: { type: Number, required: true },
  restaurantSlug: { type: String, required: true }
})

const tables = ref([])
const loading = ref(true)
const busy = ref(false)
const error = ref('')
const tableNumber = ref('')
const qrImages = ref({})

function tableUrl(table) {
  const url = new URL(`/menu/${encodeURIComponent(props.restaurantSlug)}`, window.location.origin)
  url.searchParams.set('table', table.qr_token)
  return url.toString()
}

async function readError(response, fallback) {
  try {
    const body = await response.json()
    if (typeof body.detail === 'string') return body.detail
  } catch { /* No JSON response */ }
  return fallback
}

async function loadTables() {
  loading.value = true
  error.value = ''
  try {
    const response = await apiFetch(`/api/restaurants/${props.restaurantId}/tables`)
    if (!response.ok) throw new Error(await readError(response, 'Nije moguće dohvatiti stolove.'))
    tables.value = await response.json()
    qrImages.value = {}
    const generated = await Promise.all(tables.value.map(async table => [
      table.id,
      await QRCode.toDataURL(tableUrl(table), {
        width: 600,
        margin: 2,
        color: { dark: '#292524', light: '#FFFFFF' }
      })
    ]))
    qrImages.value = Object.fromEntries(generated)
  } catch (err) {
    error.value = err.message || 'Dogodila se pogreška.'
  } finally {
    loading.value = false
  }
}

async function addTable() {
  if (busy.value) return
  const number = Number(tableNumber.value)
  if (!Number.isSafeInteger(number) || number < 1) {
    error.value = 'Unesi valjan pozitivan cijeli broj stola.'
    return
  }
  busy.value = true
  error.value = ''
  try {
    const response = await apiFetch(`/api/restaurants/${props.restaurantId}/tables`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ table_number: number })
    })
    if (!response.ok) throw new Error(await readError(response, 'Dodavanje stola nije uspjelo.'))
    tableNumber.value = ''
    await loadTables()
  } catch (err) {
    error.value = err.message || 'Dodavanje stola nije uspjelo.'
  } finally {
    busy.value = false
  }
}

async function removeTable(table) {
  if (busy.value || !window.confirm(`Obrisati stol ${table.table_number}? Njegov QR kod više neće vrijediti za buduće narudžbe.`)) return
  busy.value = true
  error.value = ''
  try {
    const response = await apiFetch(`/api/tables/${table.id}`, { method: 'DELETE' })
    if (!response.ok) throw new Error(await readError(response, 'Brisanje stola nije uspjelo.'))
    await loadTables()
  } catch (err) {
    error.value = err.message || 'Brisanje stola nije uspjelo.'
  } finally {
    busy.value = false
  }
}

function downloadTableQr(table) {
  const image = qrImages.value[table.id]
  if (!image) return
  const link = document.createElement('a')
  link.href = image
  link.download = `dineria-${props.restaurantSlug}-stol-${table.table_number}.png`
  link.click()
}

onMounted(loadTables)
</script>

<template>
  <section class="mb-8 overflow-hidden rounded-2xl border border-stone-200 bg-white">
    <div class="border-b border-stone-200 p-6">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 class="text-xl font-bold">Upravljanje stolovima</h3>
          <p class="mt-1 text-sm text-stone-500">Svaki stol ima svoj QR kod za buduće naručivanje.</p>
        </div>
        <span class="rounded-full bg-orange-50 px-3 py-1 text-sm font-semibold text-orange-700">
          {{ tables.length }} stolova
        </span>
      </div>
      <form class="mt-5 flex flex-wrap gap-3" @submit.prevent="addTable">
        <label class="sr-only" for="new-table-number">Broj stola</label>
        <input
          id="new-table-number"
          v-model="tableNumber"
          type="number"
          min="1"
          step="1"
          required
          placeholder="Broj stola, npr. 1"
          class="min-w-0 flex-1 rounded-xl border border-stone-200 px-4 py-3 outline-none focus:border-orange-500"
        />
        <button
          type="submit"
          :disabled="busy || loading"
          class="rounded-xl bg-orange-500 px-5 py-3 font-semibold text-white hover:bg-orange-600 disabled:opacity-50"
        >
          {{ busy ? 'Spremanje...' : '+ Dodaj stol' }}
        </button>
      </form>
      <p v-if="error" role="alert" class="mt-3 text-sm text-red-600">{{ error }}</p>
    </div>

    <p v-if="loading" class="p-6 text-sm text-stone-500">Učitavanje stolova...</p>
    <p v-else-if="tables.length === 0" class="p-6 text-sm text-stone-500">Još nema stolova. Dodaj prvi stol iznad.</p>
    <div v-else class="grid gap-4 p-6 sm:grid-cols-2 lg:grid-cols-3">
      <article
        v-for="table in tables"
        :key="table.id"
        class="rounded-2xl border border-stone-200 p-4"
      >
        <div class="flex items-center justify-between gap-3">
          <h4 class="font-bold">Stol {{ table.table_number }}</h4>
          <button
            type="button"
            :disabled="busy"
            class="text-sm font-medium text-red-600 hover:text-red-700 disabled:opacity-50"
            @click="removeTable(table)"
          >Obriši</button>
        </div>
        <div class="my-4 flex justify-center">
          <img
            v-if="qrImages[table.id]"
            :src="qrImages[table.id]"
            :alt="`QR kod za stol ${table.table_number}`"
            class="h-44 w-44 object-contain"
          />
        </div>
        <p class="mb-3 break-all text-xs text-stone-500">{{ tableUrl(table) }}</p>
        <button
          type="button"
          :disabled="!qrImages[table.id]"
          class="w-full rounded-xl border border-orange-300 px-4 py-2 text-sm font-semibold text-orange-700 hover:bg-orange-50 disabled:opacity-50"
          @click="downloadTableQr(table)"
        >Preuzmi QR (PNG)</button>
      </article>
    </div>
  </section>
</template>
