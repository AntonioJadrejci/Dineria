<script setup>
import { ref, computed, watch } from 'vue'
import { useRoute } from 'vue-router'
import { API_URL, apiFetch } from '../services/api'
import { useAuth } from '../composables/useAuth'
import AppHeader from '../components/AppHeader.vue'

const route = useRoute()
const { user, authReady } = useAuth()
const restaurant = ref(null)
const loading = ref(true)
const error = ref('')
const activeCategory = ref('all')
const canEdit = ref(false)
const table = ref(null)
const tableError = ref('')
const cart = ref({})
const cartOpen = ref(false)
const submitting = ref(false)
const orderError = ref('')
const receipt = ref(null)
let accessRequest = 0
let menuRequest = 0
const token = computed(() => typeof route.query.table === 'string' ? route.query.table : '')
const base = () => `${API_URL}/api/restaurants/${encodeURIComponent(route.params.slug)}`
async function readError(response, fallback) {
  try { const body = await response.json(); return typeof body.detail === 'string' ? body.detail : fallback } catch { return fallback }
}
async function checkAccess() {
  const requestId = ++accessRequest
  canEdit.value = false
  if (!authReady.value || !user.value || !restaurant.value) return
  try {
    const response = await apiFetch('/api/my/restaurants')
    if (!response.ok) return
    const restaurants = await response.json()
    if (requestId === accessRequest) canEdit.value = restaurants.some(item => item.id === restaurant.value?.id)
  } catch { if (requestId === accessRequest) canEdit.value = false }
}
async function loadMenu() {
  const request = ++menuRequest
  ++accessRequest
  const url = base(), qr = token.value
  loading.value = true
  error.value = ''; tableError.value = ''; orderError.value = ''
  restaurant.value = null; table.value = null; cart.value = {}; receipt.value = null
  cartOpen.value = false; submitting.value = false; canEdit.value = false; activeCategory.value = 'all'
  try {
    const response = await fetch(`${url}/menu`)
    if (!response.ok) throw new Error('Jelovnik nije moguće učitati.')
    const menu = await response.json()
    if (request !== menuRequest) return
    restaurant.value = menu
    if (qr) {
      try {
        const response = await fetch(`${url}/table-context?qr_token=${encodeURIComponent(qr)}`)
        if (!response.ok) throw new Error(await readError(response, 'QR kod stola nije valjan ili trenutno nije dostupan.'))
        const context = await response.json()
        if (request !== menuRequest) return
        if (context.restaurant_id !== menu.id) throw new Error('QR kod ne pripada ovom restoranu.')
        table.value = context
      } catch (err) { if (request === menuRequest) tableError.value = err.message }
    }
    if (request === menuRequest) checkAccess()
  } catch (err) { if (request === menuRequest) error.value = err.message }
  finally { if (request === menuRequest) loading.value = false }
}
const visibleCategories = computed(() => !restaurant.value ? [] : activeCategory.value === 'all' ? restaurant.value.categories : restaurant.value.categories.filter(c => c.id === activeCategory.value))
const cartItems = computed(() => (restaurant.value?.categories ?? []).flatMap(c => c.products).filter(p => cart.value[p.id] > 0).map(p => ({ ...p, quantity: cart.value[p.id] })))
const count = computed(() => cartItems.value.reduce((s,p) => s + p.quantity, 0))
const total = computed(() => cartItems.value.reduce((s,p) => s + Math.round(Number(p.price)*100)*p.quantity, 0)/100)
function formatPrice(price) { return new Intl.NumberFormat('hr-HR', {style:'currency',currency:'EUR'}).format(Number(price)) }
function changeQuantity(product, delta) {
  if (!table.value || submitting.value) return
  const current = cart.value[product.id] || 0
  if (!current && delta > 0 && cartItems.value.length >= 50) return
  const next = Math.max(0, Math.min(99, current + delta))
  if (next) cart.value[product.id] = next
  else delete cart.value[product.id]
  receipt.value = null
}
async function submitOrder() {
  if (!table.value || !count.value || submitting.value) return
  const request = menuRequest
  submitting.value = true; orderError.value = ''
  try {
    const response = await fetch(`${base()}/orders`, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({qr_token:token.value,items:cartItems.value.map(p=>({product_id:p.id,quantity:p.quantity}))})})
    if (!response.ok) throw new Error(await readError(response, 'Narudžba nije potvrđena. Provjerite s osobljem prije ponovnog slanja.'))
    const result = await response.json()
    if (request !== menuRequest) return
    receipt.value = result; cart.value = {}; cartOpen.value = false
  } catch (err) { if (request === menuRequest) orderError.value = err.message === 'Failed to fetch' ? 'Veza je prekinuta. Provjerite s osobljem je li narudžba zaprimljena prije ponovnog slanja.' : err.message }
  finally { if (request === menuRequest) submitting.value = false }
}
watch(() => [route.params.slug, route.query.table], loadMenu, {immediate:true})
watch([user, authReady], checkAccess)
</script>

<template>
  <div class="min-h-screen bg-stone-50 text-stone-900" :class="table ? 'pb-28' : ''">
    <AppHeader mode="menu" :menu-slug="restaurant?.slug ?? ''" :can-edit="canEdit" />
    <main class="mx-auto max-w-5xl px-5 py-8">
      <p v-if="loading" class="text-center text-stone-500">Učitavanje jelovnika...</p>
      <p v-else-if="error" class="text-center text-red-600">{{ error }}</p>
      <template v-else-if="restaurant">
        <section class="rounded-3xl bg-orange-50 px-6 py-10 sm:px-10">
          <div class="flex flex-wrap items-center justify-between gap-3"><p class="text-sm font-semibold uppercase tracking-widest text-orange-600">Dobrodošli</p><span v-if="table" class="rounded-full bg-orange-500 px-4 py-2 text-sm font-bold text-white">Stol {{ table.table_number }}</span></div>
          <h2 class="mt-2 text-3xl font-bold sm:text-5xl">{{ restaurant.name }}</h2>
          <p class="mt-4 max-w-xl text-stone-600">{{ restaurant.description }}</p>
          <p v-if="table" class="mt-4 text-sm text-orange-800">Odaberite proizvode i naručite direktno sa stola.</p>
          <button v-if="table" type="button" @click="cartOpen = true" class="mt-4 rounded-xl bg-orange-500 px-5 py-3 font-bold text-white">Košarica ({{ count }}) · {{ formatPrice(total) }}</button>
        </section>
        <p v-if="tableError" role="alert" class="mt-4 rounded-xl bg-red-50 p-4 text-sm text-red-700">{{ tableError }} Jelovnik možete pregledavati bez naručivanja.</p>
        <section v-if="receipt" role="status" class="mt-5 rounded-2xl border border-green-200 bg-green-50 p-5 text-green-800"><h3 class="font-bold">Narudžba #{{ receipt.id }} je zaprimljena!</h3><p class="mt-1 text-sm">Stol {{ receipt.table_number }} · {{ formatPrice(receipt.total_price) }}. Pričekajte potvrdu osoblja.</p></section>
        <nav class="my-8 flex gap-3 overflow-x-auto pb-2" aria-label="Kategorije jelovnika">
          <button @click="activeCategory = 'all'" :class="activeCategory === 'all' ? 'bg-orange-500 text-white' : 'bg-white text-stone-700 border border-stone-200'" class="shrink-0 rounded-full px-5 py-2.5 text-sm font-medium transition">Sve</button>
          <button v-for="category in restaurant.categories" :key="category.id" @click="activeCategory = category.id" :class="activeCategory === category.id ? 'bg-orange-500 text-white' : 'bg-white text-stone-700 border border-stone-200'" class="shrink-0 rounded-full px-5 py-2.5 text-sm font-medium transition">{{ category.name }}</button>
        </nav>
        <section v-for="category in visibleCategories" :key="category.id" class="mb-10">
          <h3 class="mb-5 text-2xl font-bold">{{ category.name }}</h3>
          <div class="grid gap-4 md:grid-cols-2">
            <article v-for="product in category.products" :key="product.id" class="overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-sm transition hover:shadow-md">
              <div class="flex h-full flex-col sm:flex-row">
                <img v-if="product.image_url" :src="product.image_url" :alt="product.name" loading="lazy" class="h-48 w-full object-cover sm:h-auto sm:w-40" />
                <div class="flex flex-1 flex-col justify-between p-5">
                  <div><h4 class="text-lg font-semibold">{{ product.name }}</h4><p class="mt-2 text-sm leading-relaxed text-stone-500">{{ product.description }}</p></div>
                  <div class="mt-4 flex flex-wrap items-center justify-between gap-3"><p class="text-lg font-bold text-orange-600">{{ formatPrice(product.price) }}</p>
                    <div v-if="table" class="flex items-center gap-3">
                      <button v-if="cart[product.id]" :disabled="submitting" @click="changeQuantity(product,-1)" :aria-label="`Ukloni ${product.name}`" class="h-10 w-10 rounded-xl border border-stone-200 text-xl">−</button>
                      <span v-if="cart[product.id]" class="font-semibold">{{ cart[product.id] }}</span>
                      <button :disabled="submitting || cart[product.id] >= 99 || (!cart[product.id] && cartItems.length >= 50)" @click="changeQuantity(product,1)" :aria-label="`Dodaj ${product.name}`" class="h-10 w-10 rounded-xl bg-orange-500 text-xl text-white disabled:opacity-40">+</button>
                    </div>
                  </div>
                </div>
              </div>
            </article>
          </div>
        </section>
      </template>
    </main>
    <footer class="border-t border-stone-200 py-6 text-center text-sm text-stone-400">Powered by Dineria</footer>
    <Teleport to="body">
      <div v-if="table && !cartOpen" style="position: fixed; bottom: 0; left: 0; right: 0; z-index: 9999; background: white; padding: 16px; padding-bottom: max(16px, env(safe-area-inset-bottom)); border-top: 1px solid #e7e5e4; box-shadow: 0 -4px 20px #0002;">
        <button type="button" @click="cartOpen = true" style="display: flex; justify-content: space-between; align-items: center; width: 100%; max-width: 576px; margin: auto; padding: 16px 20px; border-radius: 12px; background: #ea580c; color: white; font-weight: 700; cursor: pointer;">
          <span>Košarica ({{ count }})</span><span>{{ formatPrice(total) }}</span>
        </button>
      </div>
      <div v-if="cartOpen && table" style="position: fixed; inset: 0; z-index: 10000;" class="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-0 sm:items-center sm:p-5" @click.self="!submitting && (cartOpen = false)">
        <section role="dialog" aria-modal="true" aria-label="Vaša košarica" class="flex max-h-[90dvh] w-full max-w-lg flex-col rounded-t-3xl bg-white text-stone-900 shadow-xl sm:rounded-3xl">
          <header class="flex items-center justify-between border-b border-stone-200 p-5"><div><h2 class="text-xl font-bold">Vaša košarica</h2><p class="text-sm text-stone-500">Stol {{ table.table_number }}</p></div><button :disabled="submitting" @click="cartOpen = false" aria-label="Zatvori košaricu" class="rounded-xl bg-stone-100 px-4 py-2 text-xl">×</button></header>
          <div class="overflow-y-auto p-5"><p v-if="!count" class="text-stone-500">Košarica je prazna.</p><div v-for="product in cartItems" :key="product.id" class="flex flex-wrap items-center justify-between gap-3 border-b border-stone-100 py-4"><div><p class="font-semibold">{{ product.name }}</p><p class="text-sm text-stone-500">{{ formatPrice(product.price * product.quantity) }}</p></div><div class="flex items-center gap-3"><button :disabled="submitting" @click="changeQuantity(product,-1)" class="h-10 w-10 rounded-xl border">−</button><span>{{ product.quantity }}</span><button :disabled="submitting || product.quantity >= 99" @click="changeQuantity(product,1)" class="h-10 w-10 rounded-xl bg-orange-500 text-white disabled:opacity-40">+</button></div></div></div>
          <div class="border-t border-stone-200 p-5"><div class="mb-3 flex justify-between text-lg font-bold"><span>Ukupno (procjena)</span><span>{{ formatPrice(total) }}</span></div><p v-if="orderError" role="alert" class="mb-3 text-sm text-red-600">{{ orderError }}</p><button :disabled="submitting || !count" @click="submitOrder" class="w-full rounded-xl bg-orange-500 px-5 py-4 font-bold text-white disabled:opacity-50">{{ submitting ? 'Slanje narudžbe...' : 'Pošalji narudžbu' }}</button></div>
        </section>
      </div>
    </Teleport>
  </div>
</template>

