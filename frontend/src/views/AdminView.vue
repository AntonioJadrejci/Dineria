<script setup>
import { ref, computed, onMounted } from 'vue'
import { apiFetch, API_URL } from '../services/api'
import QRCode from 'qrcode'
import AppHeader from '../components/AppHeader.vue'
import RestaurantTables from '../components/RestaurantTables.vue'

const restaurant = ref(null)
const restaurantSlug = computed(() => restaurant.value?.slug ?? '')
const myRestaurants = ref([])
const selectedRestaurantSlug = ref(sessionStorage.getItem('dineria-selected-restaurant') || '')
const switchingRestaurant = ref(false)
const hasNoRestaurant = ref(false)
const creatingRestaurant = ref(false)
const showRestaurantForm = ref(false)
const restaurantFormError = ref('')
const showDeleteRestaurantDialog = ref(false)
const deleteRestaurantConfirmation = ref('')
const deletingRestaurant = ref(false)
const deleteRestaurantError = ref('')

const showDeleteAccountDialog = ref(false)
const deleteAccountConfirmation = ref('')
const deletingAccount = ref(false)
const deleteAccountError = ref('')

const restaurantForm = ref({
  name: '',
  slug: '',
  description: ''
})

const loading = ref(true)
const error = ref('')

const showProductForm = ref(false)
const saving = ref(false)
const formError = ref('')
const editingProductId = ref(null)
const selectedImage = ref(null)
const currentImageUrl = ref(null)

const productForm = ref({
  name: '',
  description: '',
  price: '',
  category_id: ''
})

const showCategoryForm = ref(false)
const editingCategoryId = ref(null)
const categoryName = ref('')
const categorySaving = ref(false)
const categoryError = ref('')

const qrCodeDataUrl = ref('')
const qrError = ref('')

// DOSTUPNOST PROIZVODA

const updatingAvailabilityId = ref(null)
const availabilityError = ref('')

const menuUrl = computed(() => {
  if (!restaurant.value?.slug) return ''

  return `${window.location.origin}/menu/${encodeURIComponent(restaurant.value.slug)}`
})

async function generateQrCode() {
  if (!menuUrl.value) return

  qrError.value = ''

  try {
    qrCodeDataUrl.value = await QRCode.toDataURL(menuUrl.value, {
      width: 600,
      margin: 2,
      color: {
        dark: '#292524',
        light: '#FFFFFF'
      }
    })
  } catch {
    qrError.value = 'Nije moguće generirati QR kod.'
  }
}

function downloadQrCode() {
  if (!qrCodeDataUrl.value) return

  const link = document.createElement('a')
  link.href = qrCodeDataUrl.value
  link.download = `dineria-${restaurant.value.slug}-qr.png`
  link.click()
}

async function loadDashboard(preferredSlug = selectedRestaurantSlug.value) {
  loading.value = true
  error.value = ''
  availabilityError.value = ''
  hasNoRestaurant.value = false
  qrCodeDataUrl.value = ''
  qrError.value = ''

  try {
    const myRestaurantsResponse = await apiFetch('/api/my/restaurants')

    if (!myRestaurantsResponse.ok) {
      throw new Error('Nije moguće dohvatiti tvoje restorane.')
    }

    const availableRestaurants = await myRestaurantsResponse.json()
    myRestaurants.value = availableRestaurants

    if (availableRestaurants.length === 0) {
      restaurant.value = null
      selectedRestaurantSlug.value = ''
      sessionStorage.removeItem('dineria-selected-restaurant')
      hasNoRestaurant.value = true
      return
    }

    const selected = availableRestaurants.find(
      item => item.slug === preferredSlug
    ) ?? availableRestaurants[0]

    selectedRestaurantSlug.value = selected.slug
    sessionStorage.setItem('dineria-selected-restaurant', selected.slug)

    const response = await fetch(
      `${API_URL}/api/restaurants/${encodeURIComponent(selected.slug)}/menu`,
      { cache: 'no-store' }
    )

    if (!response.ok) {
      throw new Error('Nije moguće učitati podatke restorana.')
    }

    restaurant.value = await response.json()
    await generateQrCode()

  } catch (err) {
    restaurant.value = null
    error.value = err.message
  } finally {
    loading.value = false
  }
}

async function changeRestaurant(event) {
  const slug = event.target.value

  if (
    !slug ||
    slug === selectedRestaurantSlug.value ||
    switchingRestaurant.value ||
    updatingAvailabilityId.value !== null
  ) return

  switchingRestaurant.value = true
  showProductForm.value = false
  showCategoryForm.value = false

  try {
    await loadDashboard(slug)
  } finally {
    switchingRestaurant.value = false
  }
}

function openRestaurantForm() {
  restaurantForm.value = {
    name: '',
    slug: '',
    description: ''
  }

  restaurantFormError.value = ''
  showRestaurantForm.value = true
  showProductForm.value = false
  showCategoryForm.value = false
}

function closeRestaurantForm() {
  if (creatingRestaurant.value) return

  showRestaurantForm.value = false
  restaurantFormError.value = ''
}

async function createRestaurant() {
  if (creatingRestaurant.value) return

  creatingRestaurant.value = true
  restaurantFormError.value = ''

  try {
    const response = await apiFetch('/api/restaurants', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        name: restaurantForm.value.name.trim(),
        slug: restaurantForm.value.slug.trim().toLowerCase(),
        description: restaurantForm.value.description.trim()
      })
    })

    if (response.status === 409) {
      throw new Error('Ova URL oznaka restorana već postoji. Odaberi drugu.')
    }

    if (!response.ok) {
      throw new Error('Kreiranje restorana nije uspjelo.')
    }

    const createdRestaurant = await response.json()

    await loadDashboard(createdRestaurant.slug)

    if (!error.value) {
      showRestaurantForm.value = false
      restaurantForm.value = {
        name: '',
        slug: '',
        description: ''
      }
    }
  } catch (err) {
    restaurantFormError.value = err.message
  } finally {
    creatingRestaurant.value = false
  }
}

function openDeleteRestaurantDialog() {
  if (!restaurant.value || deletingRestaurant.value) return

  deleteRestaurantConfirmation.value = ''
  deleteRestaurantError.value = ''
  showDeleteRestaurantDialog.value = true
}

function closeDeleteRestaurantDialog() {
  if (deletingRestaurant.value) return

  showDeleteRestaurantDialog.value = false
  deleteRestaurantConfirmation.value = ''
  deleteRestaurantError.value = ''
}

async function deleteRestaurant() {
  if (deletingRestaurant.value || !restaurant.value) return
  if (deleteRestaurantConfirmation.value !== restaurant.value.name) return

  deletingRestaurant.value = true
  deleteRestaurantError.value = ''

  const restaurantId = restaurant.value.id
  const deletedSlug = restaurant.value.slug

  try {
    const response = await apiFetch(`/api/restaurants/${restaurantId}`, {
      method: 'DELETE'
    })

    if (!response.ok) {
      let message = 'Brisanje restorana nije uspjelo.'

      try {
        const body = await response.json()
        if (typeof body.detail === 'string') message = body.detail
      } catch {}

      throw new Error(message)
    }

    showDeleteRestaurantDialog.value = false
    deleteRestaurantConfirmation.value = ''
    showProductForm.value = false
    showCategoryForm.value = false

    if (selectedRestaurantSlug.value === deletedSlug) {
      selectedRestaurantSlug.value = ''
      sessionStorage.removeItem('dineria-selected-restaurant')
    }

    await loadDashboard('')

  } catch (err) {
    deleteRestaurantError.value = err.message || 'Brisanje restorana nije uspjelo.'
  } finally {
    deletingRestaurant.value = false
  }
}

function openDeleteAccountDialog() {
  if (deletingAccount.value) return

  deleteAccountConfirmation.value = ''
  deleteAccountError.value = ''
  showDeleteAccountDialog.value = true
}

function closeDeleteAccountDialog() {
  if (deletingAccount.value) return

  showDeleteAccountDialog.value = false
  deleteAccountConfirmation.value = ''
  deleteAccountError.value = ''
}

async function deleteAccount() {
  if (
    deletingAccount.value ||
    deleteAccountConfirmation.value !== 'OBRIŠI'
  ) return

  deletingAccount.value = true
  deleteAccountError.value = ''

  try {
    const response = await apiFetch('/api/me', {
      method: 'DELETE'
    })

    if (!response.ok) {
      let message = 'Brisanje računa nije uspjelo.'

      try {
        const body = await response.json()
        if (typeof body.detail === 'string') message = body.detail
      } catch {}

      throw new Error(message)
    }

    for (const storage of [window.localStorage, window.sessionStorage]) {
      for (let i = storage.length - 1; i >= 0; i--) {
        const key = storage.key(i)

        if (key && /^sb-.*-auth-token$/.test(key)) {
          storage.removeItem(key)
        }
      }
    }

    sessionStorage.removeItem('dineria-selected-restaurant')
    window.location.replace('/')

  } catch (err) {
    deleteAccountError.value = err.message || 'Brisanje računa nije uspjelo.'
    deletingAccount.value = false
  }
}

const products = computed(() => {
  if (!restaurant.value) return []

  return restaurant.value.categories.flatMap(category =>
    category.products.map(product => ({
      ...product,
      categoryName: category.name
    }))
  )
})

const categoryCount = computed(
  () => restaurant.value?.categories.length ?? 0
)

const productCount = computed(
  () => products.value.length
)

const unavailableProductCount = computed(
  () => products.value.filter(product => product.is_available === false).length
)

const availableProductCount = computed(
  () => productCount.value - unavailableProductCount.value
)

const dashboardBusy = computed(() =>
  switchingRestaurant.value ||
  saving.value ||
  categorySaving.value ||
  creatingRestaurant.value ||
  deletingRestaurant.value ||
  deletingAccount.value ||
  updatingAvailabilityId.value !== null
)

function formatPrice(price) {
  return new Intl.NumberFormat('hr-HR', {
    style: 'currency',
    currency: 'EUR'
  }).format(Number(price))
}

// PROMJENA DOSTUPNOSTI

async function toggleProductAvailability(product) {
  if (dashboardBusy.value) return

  updatingAvailabilityId.value = product.id
  availabilityError.value = ''

  const restaurantId = restaurant.value?.id
  const newAvailability = product.is_available === false

  try {
    const response = await apiFetch(
      `/api/products/${product.id}/availability`,
      {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          is_available: newAvailability
        })
      }
    )

    if (!response.ok) {
      let message = 'Promjena dostupnosti proizvoda nije uspjela.'

      try {
        const body = await response.json()

        if (typeof body.detail === 'string') {
          message = body.detail
        }
      } catch {}

      throw new Error(message)
    }

    const updatedProduct = await response.json()

    if (restaurant.value?.id !== restaurantId) return

    for (const category of restaurant.value.categories) {
      const existingProduct = category.products.find(
        item => item.id === product.id
      )

      if (existingProduct) {
        existingProduct.is_available = updatedProduct.is_available
        break
      }
    }

  } catch (err) {
    availabilityError.value = err.message
  } finally {
    updatingAvailabilityId.value = null
  }
}

function openProductForm(product = null) {
  selectedImage.value = null
  editingProductId.value = product?.id ?? null
  currentImageUrl.value = product?.image_url ?? null

  productForm.value = {
    name: product?.name ?? '',
    description: product?.description ?? '',
    price: product?.price ?? '',
    category_id:
      product?.category_id ??
      restaurant.value?.categories[0]?.id ??
      ''
  }

  formError.value = ''
  showProductForm.value = true
}

function closeProductForm() {
  if (saving.value) return

  showProductForm.value = false
  formError.value = ''
  selectedImage.value = null
  editingProductId.value = null
  currentImageUrl.value = null
}

function handleImageChange(event) {
  const file = event.target.files?.[0]

  selectedImage.value = null
  formError.value = ''

  if (!file) return

  const allowedTypes = [
    'image/jpeg',
    'image/png',
    'image/webp'
  ]

  if (!allowedTypes.includes(file.type)) {
    formError.value = 'Dopušteni su samo JPG, PNG i WebP.'
    event.target.value = ''
    return
  }

  if (file.size > 5 * 1024 * 1024) {
    formError.value = 'Fotografija ne smije biti veća od 5 MB.'
    event.target.value = ''
    return
  }

  selectedImage.value = file
}

async function uploadProductImage(productId) {
  if (!selectedImage.value) return

  const formData = new FormData()
  formData.append('file', selectedImage.value)

  const response = await apiFetch(
    `/api/products/${productId}/image`,
    {
      method: 'POST',
      body: formData
    }
  )

  if (!response.ok) {
    throw new Error('Upload fotografije nije uspio.')
  }

  return await response.json()
}

async function saveProduct() {
  if (saving.value) return

  saving.value = true
  formError.value = ''

  try {
    const isEditing = editingProductId.value !== null

    const url = isEditing
      ? `/api/products/${editingProductId.value}`
      : '/api/products'

    const response = await apiFetch(url, {
      method: isEditing ? 'PATCH' : 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        name: productForm.value.name.trim(),
        description: productForm.value.description.trim(),
        price: productForm.value.price,
        category_id: Number(productForm.value.category_id)
      })
    })

    if (!response.ok) {
      throw new Error('Spremanje proizvoda nije uspjelo.')
    }

    const savedProduct = await response.json()

    if (selectedImage.value) {
      try {
        await uploadProductImage(savedProduct.id)
      } catch {
        editingProductId.value = savedProduct.id
        await loadDashboard()

        throw new Error(
          'Proizvod je spremljen, ali fotografija nije. ' +
          'Pokušaj ponovno dodati fotografiju.'
        )
      }
    }

    showProductForm.value = false
    selectedImage.value = null
    editingProductId.value = null
    currentImageUrl.value = null

    await loadDashboard()

  } catch (err) {
    formError.value = err.message
  } finally {
    saving.value = false
  }
}

async function deleteProduct(product) {
  if (dashboardBusy.value) return

  const confirmed = window.confirm(
    `Jesi li siguran da želiš obrisati proizvod "${product.name}"?`
  )

  if (!confirmed) return

  saving.value = true

  try {
    const response = await apiFetch(
      `/api/products/${product.id}`,
      { method: 'DELETE' }
    )

    if (!response.ok) {
      throw new Error('Brisanje proizvoda nije uspjelo.')
    }

    await loadDashboard()

  } catch (err) {
    window.alert(err.message)
  } finally {
    saving.value = false
  }
}

function openCategoryForm(category = null) {
  editingCategoryId.value = category?.id ?? null
  categoryName.value = category?.name ?? ''
  categoryError.value = ''
  showCategoryForm.value = true
}

function closeCategoryForm() {
  if (categorySaving.value) return

  showCategoryForm.value = false
  categoryError.value = ''
}

async function saveCategory() {
  if (categorySaving.value) return

  const name = categoryName.value.trim()

  if (!name) {
    categoryError.value = 'Unesi naziv kategorije.'
    return
  }

  categorySaving.value = true
  categoryError.value = ''

  try {
    const isEditing = editingCategoryId.value !== null

    const url = isEditing
      ? `/api/categories/${editingCategoryId.value}`
      : '/api/categories'

    const body = isEditing
      ? { name }
      : {
          name,
          restaurant_id: restaurant.value.id
        }

    const response = await apiFetch(url, {
      method: isEditing ? 'PATCH' : 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(body)
    })

    if (!response.ok) {
      throw new Error('Spremanje kategorije nije uspjelo.')
    }

    showCategoryForm.value = false
    await loadDashboard()

  } catch (err) {
    categoryError.value = err.message
  } finally {
    categorySaving.value = false
  }
}

async function deleteCategory(category) {
  if (dashboardBusy.value) return

  if (category.products.length > 0) {
    window.alert('Ne možeš obrisati kategoriju koja sadrži proizvode.')
    return
  }

  const confirmed = window.confirm(
    `Želiš li obrisati kategoriju "${category.name}"?`
  )

  if (!confirmed) return

  categorySaving.value = true

  try {
    const response = await apiFetch(
      `/api/categories/${category.id}`,
      { method: 'DELETE' }
    )

    if (!response.ok) {
      throw new Error('Brisanje kategorije nije uspjelo.')
    }

    await loadDashboard()

  } catch (err) {
    window.alert(err.message)
  } finally {
    categorySaving.value = false
  }
}

onMounted(loadDashboard)
</script>

<template>
  <div class="min-h-screen bg-stone-50 text-stone-900">
    <AppHeader mode="admin" :menu-slug="restaurantSlug" />

    <main class="mx-auto max-w-6xl px-5 py-10">

      <p v-if="loading" class="text-stone-500">
        Učitavanje dashboarda...
      </p>

      <p v-else-if="error" class="text-red-600">
        {{ error }}
      </p>

      <!-- KREIRANJE RESTORANA -->

      <div
        v-else-if="hasNoRestaurant || showRestaurantForm"
        class="mx-auto max-w-xl rounded-3xl border border-stone-200 bg-white p-8 shadow-sm"
      >
        <div class="mb-8 text-center">
          <h2 class="text-3xl font-bold">
            {{ hasNoRestaurant ? 'Dobrodošao u Dineriju!' : 'Novi restoran' }}
          </h2>

          <p class="mt-3 text-stone-500">
            {{ hasNoRestaurant
              ? 'Kreiraj svoj restoran i počni uređivati digitalni jelovnik.'
              : 'Dodaj još jedan restoran na svoj račun.' }}
          </p>
        </div>

        <form @submit.prevent="createRestaurant" class="space-y-5">

          <div>
            <label class="mb-2 block text-sm font-medium">
              Naziv restorana
            </label>

            <input
              v-model="restaurantForm.name"
              type="text"
              required
              maxlength="150"
              placeholder="npr. Pizzeria Roma"
              class="w-full rounded-xl border border-stone-200 px-4 py-3 outline-none focus:border-orange-500"
            />
          </div>

          <div>
            <label class="mb-2 block text-sm font-medium">
              URL oznaka restorana
            </label>

            <input
              v-model="restaurantForm.slug"
              type="text"
              required
              pattern="[a-z0-9]+(-[a-z0-9]+)*"
              maxlength="150"
              placeholder="npr. pizzeria-roma"
              class="w-full rounded-xl border border-stone-200 px-4 py-3 outline-none focus:border-orange-500"
            />

            <p class="mt-2 text-xs text-stone-400">
              Koristi mala slova, brojeve i crtice, bez razmaka.
              Primjer: pizzeria-roma
            </p>
          </div>

          <div>
            <label class="mb-2 block text-sm font-medium">
              Opis restorana (neobavezno)
            </label>

            <textarea
              v-model="restaurantForm.description"
              rows="3"
              maxlength="1000"
              placeholder="Kratki opis restorana..."
              class="w-full resize-none rounded-xl border border-stone-200 px-4 py-3 outline-none focus:border-orange-500"
            ></textarea>
          </div>

          <p v-if="restaurantFormError" role="alert" class="text-sm text-red-600">
            {{ restaurantFormError }}
          </p>

          <button
            type="submit"
            :disabled="creatingRestaurant"
            class="w-full rounded-xl bg-orange-500 px-4 py-3 font-semibold text-white hover:bg-orange-600 disabled:opacity-50"
          >
            {{ creatingRestaurant ? 'Kreiranje...' : 'Kreiraj restoran' }}
          </button>

          <button
            v-if="!hasNoRestaurant"
            type="button"
            @click="closeRestaurantForm"
            :disabled="creatingRestaurant"
            class="w-full rounded-xl border border-stone-200 px-4 py-3 font-semibold text-stone-700 hover:bg-stone-50 disabled:opacity-50"
          >
            Odustani i vrati se na dashboard
          </button>

        </form>
      </div>

      <template v-else-if="restaurant">

        <!-- ODABIR RESTORANA -->

        <section class="mb-8 rounded-2xl border border-stone-200 bg-white p-6">
          <label for="restaurant-selector" class="mb-2 block text-sm font-semibold text-stone-700">
            Odabrani restoran
          </label>

          <select
            id="restaurant-selector"
            :value="selectedRestaurantSlug"
            @change="changeRestaurant"
            :disabled="dashboardBusy"
            class="w-full rounded-xl border border-stone-200 bg-white px-4 py-3 outline-none focus:border-orange-500 disabled:opacity-50"
          >
            <option
              v-for="item in myRestaurants"
              :key="item.id"
              :value="item.slug"
            >
              {{ item.name }}
            </option>
          </select>

          <p class="mt-2 text-xs text-stone-500">
            Prikazani su samo restorani kojima tvoj račun ima pristup.
          </p>
        </section>

        <div class="mb-8 flex flex-wrap justify-end gap-3">

          <button
            type="button"
            @click="openRestaurantForm"
            :disabled="dashboardBusy"
            class="rounded-xl bg-orange-500 px-5 py-3 text-sm font-semibold text-white hover:bg-orange-600 disabled:opacity-50"
          >
            + Novi restoran
          </button>

          <button
            type="button"
            @click="openDeleteRestaurantDialog"
            :disabled="dashboardBusy"
            class="rounded-xl border border-red-200 px-5 py-3 text-sm font-semibold text-red-600 hover:bg-red-50 disabled:opacity-50"
          >
            Obriši restoran
          </button>

        </div>

        <!-- NASLOV -->

        <div class="mb-8">
          <p class="mb-2 text-sm font-semibold text-orange-600">
            ADMIN DASHBOARD
          </p>

          <h2 class="text-3xl font-bold">
            {{ restaurant.name }}
          </h2>

          <p class="mt-2 text-stone-500">
            Upravljaj kategorijama i proizvodima svojeg restorana.
          </p>
        </div>

        <!-- STATISTIKA -->

        <div class="mb-10 grid grid-cols-2 gap-4 lg:grid-cols-4">

          <div class="rounded-2xl border border-stone-200 bg-white p-5">
            <p class="text-sm text-stone-500">Kategorije</p>
            <p class="mt-2 text-3xl font-bold">
              {{ categoryCount }}
            </p>
          </div>

          <div class="rounded-2xl border border-stone-200 bg-white p-5">
            <p class="text-sm text-stone-500">Svi proizvodi</p>
            <p class="mt-2 text-3xl font-bold">
              {{ productCount }}
            </p>
          </div>

          <div class="rounded-2xl border border-green-200 bg-white p-5">
            <p class="text-sm text-stone-500">Dostupni</p>
            <p class="mt-2 text-3xl font-bold text-green-600">
              {{ availableProductCount }}
            </p>
          </div>

          <div class="rounded-2xl border border-red-200 bg-white p-5">
            <p class="text-sm text-stone-500">Nedostupni</p>
            <p class="mt-2 text-3xl font-bold text-red-600">
              {{ unavailableProductCount }}
            </p>
          </div>

        </div>

        <!-- QR KOD RESTORANA -->

        <section class="mb-8 rounded-2xl border border-stone-200 bg-white p-6">
          <div class="flex flex-col items-center gap-6 sm:flex-row">

            <div class="flex h-44 w-44 shrink-0 items-center justify-center rounded-2xl border border-stone-200 bg-white p-3">

              <img
                v-if="qrCodeDataUrl"
                :src="qrCodeDataUrl"
                alt="QR kod jelovnika restorana"
                class="h-full w-full object-contain"
              />

              <span v-else class="text-center text-sm text-stone-400">
                Generiranje QR koda...
              </span>

            </div>

            <div class="min-w-0 flex-1">
              <h3 class="text-xl font-bold">QR kod restorana</h3>

              <p class="mt-2 text-sm text-stone-500">
                Ovaj QR kod otvara digitalni jelovnik bez naručivanja.
                Za naručivanje koristi zasebne QR kodove stolova.
              </p>

              <p class="mt-3 break-all text-xs text-stone-400">
                {{ menuUrl }}
              </p>

              <p v-if="qrError" class="mt-2 text-sm text-red-600">
                {{ qrError }}
              </p>

              <button
                type="button"
                :disabled="!qrCodeDataUrl"
                @click="downloadQrCode"
                class="mt-5 rounded-xl bg-orange-500 px-5 py-3 text-sm font-semibold text-white hover:bg-orange-600 disabled:opacity-50"
              >
                Preuzmi QR kod (PNG)
              </button>

            </div>
          </div>
        </section>

        <!-- STOLOVI -->

        <RestaurantTables
          :key="restaurant.id"
          :restaurant-id="restaurant.id"
          :restaurant-slug="restaurant.slug"
        />

        <!-- KATEGORIJE -->

        <section class="mb-8 overflow-hidden rounded-2xl border border-stone-200 bg-white">

          <div class="flex flex-wrap items-center justify-between gap-4 border-b border-stone-200 p-6">

            <h3 class="text-xl font-bold">Kategorije</h3>

            <button
              type="button"
              @click="openCategoryForm()"
              :disabled="dashboardBusy"
              class="rounded-xl bg-orange-500 px-4 py-2 text-sm font-semibold text-white hover:bg-orange-600 disabled:opacity-50"
            >
              + Dodaj kategoriju
            </button>

          </div>

          <div class="divide-y divide-stone-100">

            <div
              v-for="category in restaurant.categories"
              :key="category.id"
              class="flex flex-wrap items-center justify-between gap-4 p-5"
            >
              <div>
                <h4 class="font-semibold">{{ category.name }}</h4>

                <p class="mt-1 text-sm text-stone-500">
                  {{ category.products.length }} proizvoda
                </p>
              </div>

              <div class="flex items-center gap-5">

                <button
                  type="button"
                  @click="openCategoryForm(category)"
                  :disabled="dashboardBusy"
                  class="text-sm font-medium text-orange-600 hover:text-orange-700 disabled:opacity-50"
                >
                  Uredi
                </button>

                <button
                  type="button"
                  @click="deleteCategory(category)"
                  :disabled="dashboardBusy"
                  class="text-sm font-medium text-red-500 hover:text-red-700 disabled:opacity-50"
                >
                  Obriši
                </button>

              </div>
            </div>

            <p
              v-if="restaurant.categories.length === 0"
              class="p-6 text-sm text-stone-500"
            >
              Još nema kategorija.
            </p>

          </div>
        </section>

        <!-- PROIZVODI -->

        <section class="overflow-hidden rounded-2xl border border-stone-200 bg-white">

          <div class="flex flex-wrap items-center justify-between gap-4 border-b border-stone-200 p-6">

            <div>
              <h3 class="text-xl font-bold">Proizvodi</h3>

              <p class="mt-1 text-sm text-stone-500">
                Upravljaj proizvodima i njihovom dostupnošću.
              </p>
            </div>

            <button
              type="button"
              @click="openProductForm()"
              :disabled="categoryCount === 0 || dashboardBusy"
              class="rounded-xl bg-orange-500 px-4 py-2 text-sm font-semibold text-white hover:bg-orange-600 disabled:opacity-50"
            >
              + Dodaj proizvod
            </button>

          </div>

          <div
            v-if="availabilityError"
            role="alert"
            class="m-4 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
          >
            {{ availabilityError }}
          </div>

          <div class="divide-y divide-stone-100">

            <div
              v-for="product in products"
              :key="product.id"
              class="flex flex-wrap items-center justify-between gap-4 p-5 transition"
              :class="product.is_available === false ? 'bg-stone-50' : 'bg-white'"
            >

              <div class="flex min-w-0 items-center gap-4">

                <img
                  v-if="product.image_url"
                  :src="product.image_url"
                  :alt="product.name"
                  class="h-16 w-16 shrink-0 rounded-xl object-cover"
                  :class="{ 'grayscale opacity-60': product.is_available === false }"
                />

                <div
                  v-else
                  class="flex h-16 w-16 shrink-0 items-center justify-center rounded-xl bg-stone-100 text-xs text-stone-400"
                >
                  Bez slike
                </div>

                <div class="min-w-0">

                  <h4 class="font-semibold">
                    {{ product.name }}
                  </h4>

                  <p class="mt-1 text-sm text-stone-500">
                    {{ product.categoryName }}
                  </p>

                  <span
                    class="mt-2 inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold"
                    :class="product.is_available === false
                      ? 'bg-red-100 text-red-700'
                      : 'bg-green-100 text-green-700'"
                  >
                    <span
                      class="h-1.5 w-1.5 rounded-full"
                      :class="product.is_available === false
                        ? 'bg-red-500'
                        : 'bg-green-500'"
                    ></span>

                    {{ product.is_available === false ? 'Nedostupno' : 'Dostupno' }}
                  </span>

                </div>
              </div>

              <div class="flex flex-wrap items-center gap-4">

                <span class="font-semibold text-orange-600">
                  {{ formatPrice(product.price) }}
                </span>

                <!-- GUMB DOSTUPNOSTI -->

                <button
                  type="button"
                  @click="toggleProductAvailability(product)"
                  :disabled="dashboardBusy"
                  class="rounded-lg border px-3 py-2 text-xs font-semibold transition disabled:cursor-not-allowed disabled:opacity-50"
                  :class="product.is_available === false
                    ? 'border-green-200 bg-green-50 text-green-700 hover:bg-green-100'
                    : 'border-stone-200 bg-white text-stone-600 hover:bg-stone-100'"
                >
                  {{
                    updatingAvailabilityId === product.id
                      ? 'Spremanje...'
                      : product.is_available === false
                        ? 'Omogući'
                        : 'Onemogući'
                  }}
                </button>

                <button
                  type="button"
                  @click="openProductForm(product)"
                  :disabled="dashboardBusy"
                  class="text-sm font-medium text-orange-600 hover:text-orange-700 disabled:opacity-50"
                >
                  Uredi
                </button>

                <button
                  type="button"
                  @click="deleteProduct(product)"
                  :disabled="dashboardBusy"
                  class="text-sm font-medium text-red-500 hover:text-red-700 disabled:opacity-50"
                >
                  Obriši
                </button>

              </div>
            </div>

            <p
              v-if="products.length === 0"
              class="p-6 text-sm text-stone-500"
            >
              Trenutačno nema proizvoda.
            </p>

          </div>
        </section>

      </template>

      <!-- POSTAVKE RAČUNA -->

      <section
        v-if="!loading && !error"
        class="mt-10 rounded-2xl border border-red-200 bg-white p-6"
      >
        <h3 class="text-xl font-bold text-stone-900">
          Postavke računa
        </h3>

        <p class="mt-2 text-sm leading-6 text-stone-600">
          Brisanjem računa trajno se brišu restorani kojima jedini upravljaš,
          njihove kategorije, proizvodi i fotografije.
          Ovu radnju nije moguće poništiti.
        </p>

        <button
          type="button"
          @click="openDeleteAccountDialog"
          :disabled="dashboardBusy"
          class="mt-5 rounded-xl border border-red-300 px-5 py-3 text-sm font-semibold text-red-700 hover:bg-red-50 disabled:opacity-50"
        >
          Obriši moj račun
        </button>

      </section>

    </main>

    <!-- BRISANJE RAČUNA -->

    <div
      v-if="showDeleteAccountDialog"
      class="fixed inset-0 z-[60] flex items-center justify-center bg-black/60 p-4"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="delete-account-title"
        class="max-h-[90vh] w-full max-w-md overflow-y-auto rounded-3xl bg-white p-6 shadow-xl sm:p-8"
      >
        <h3 id="delete-account-title" class="text-2xl font-bold text-red-700">
          Trajno brisanje računa
        </h3>

        <p class="mt-4 text-sm leading-6 text-stone-600">
          Obrisat će se tvoj korisnički račun te svi restorani kojima jedini upravljaš,
          zajedno s kategorijama, proizvodima i fotografijama.
          Ovu radnju nije moguće poništiti.
        </p>

        <p class="mt-3 text-sm leading-6 text-stone-600">
          Ako neki restoran ima još administratora, brisanje računa bit će odbijeno.
        </p>

        <label for="delete-account-confirm" class="mt-5 block text-sm font-medium">
          Za potvrdu upiši <strong>OBRIŠI</strong>:
        </label>

        <input
          id="delete-account-confirm"
          v-model="deleteAccountConfirmation"
          type="text"
          autocomplete="off"
          :disabled="deletingAccount"
          class="mt-2 w-full rounded-xl border border-stone-200 px-4 py-3 outline-none focus:border-red-500 disabled:opacity-50"
        />

        <p v-if="deleteAccountError" role="alert" class="mt-3 text-sm text-red-700">
          {{ deleteAccountError }}
        </p>

        <div class="mt-6 flex flex-col gap-3 sm:flex-row">

          <button
            type="button"
            @click="closeDeleteAccountDialog"
            :disabled="deletingAccount"
            class="flex-1 rounded-xl border border-stone-200 px-4 py-3 font-semibold hover:bg-stone-50 disabled:opacity-50"
          >
            Odustani
          </button>

          <button
            type="button"
            @click="deleteAccount"
            :disabled="deletingAccount || deleteAccountConfirmation !== 'OBRIŠI'"
            class="flex-1 rounded-xl bg-red-700 px-4 py-3 font-semibold text-white hover:bg-red-800 disabled:opacity-50"
          >
            {{ deletingAccount ? 'Brisanje...' : 'Trajno obriši račun' }}
          </button>

        </div>
      </div>
    </div>

    <!-- BRISANJE RESTORANA -->

    <div
      v-if="showDeleteRestaurantDialog"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="delete-restaurant-title"
        class="w-full max-w-md rounded-3xl bg-white p-6 shadow-xl sm:p-8"
      >
        <h3 id="delete-restaurant-title" class="text-2xl font-bold text-red-600">
          Trajno brisanje restorana
        </h3>

        <p class="mt-4 text-sm leading-6 text-stone-600">
          Brisanjem restorana <strong>{{ restaurant?.name }}</strong>
          trajno će se ukloniti njegove kategorije, proizvodi i pripadajuće fotografije.
          Ovu radnju nije moguće poništiti.
        </p>

        <label for="delete-restaurant-confirm" class="mt-5 block text-sm font-medium">
          Za potvrdu upiši točan naziv restorana:
          <strong>{{ restaurant?.name }}</strong>
        </label>

        <input
          id="delete-restaurant-confirm"
          v-model="deleteRestaurantConfirmation"
          type="text"
          autocomplete="off"
          :disabled="deletingRestaurant"
          class="mt-2 w-full rounded-xl border border-stone-200 px-4 py-3 outline-none focus:border-red-500"
        />

        <p v-if="deleteRestaurantError" role="alert" class="mt-3 text-sm text-red-600">
          {{ deleteRestaurantError }}
        </p>

        <div class="mt-6 flex flex-col gap-3 sm:flex-row">

          <button
            type="button"
            @click="closeDeleteRestaurantDialog"
            :disabled="deletingRestaurant"
            class="flex-1 rounded-xl border border-stone-200 px-4 py-3 font-semibold hover:bg-stone-50 disabled:opacity-50"
          >
            Odustani
          </button>

          <button
            type="button"
            @click="deleteRestaurant"
            :disabled="deletingRestaurant || deleteRestaurantConfirmation !== restaurant?.name"
            class="flex-1 rounded-xl bg-red-600 px-4 py-3 font-semibold text-white hover:bg-red-700 disabled:opacity-50"
          >
            {{ deletingRestaurant ? 'Brisanje...' : 'Trajno obriši' }}
          </button>

        </div>
      </div>
    </div>

    <!-- MODAL PROIZVODA -->

    <div
      v-if="showProductForm"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="product-modal-title"
        class="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-3xl bg-white p-6 shadow-xl sm:p-8"
      >
        <div class="mb-6 flex items-center justify-between">

          <h3 id="product-modal-title" class="text-2xl font-bold">
            {{ editingProductId !== null ? 'Uredi proizvod' : 'Novi proizvod' }}
          </h3>

          <button
            type="button"
            @click="closeProductForm"
            :disabled="saving"
            aria-label="Zatvori obrazac"
            class="text-2xl text-stone-400 hover:text-stone-700 disabled:opacity-50"
          >
            &times;
          </button>

        </div>

        <form @submit.prevent="saveProduct" class="space-y-5">

          <div>
            <label for="product-name" class="mb-2 block text-sm font-medium">
              Naziv proizvoda
            </label>

            <input
              id="product-name"
              v-model="productForm.name"
              type="text"
              required
              maxlength="150"
              placeholder="npr. Pizza Margherita"
              class="w-full rounded-xl border border-stone-200 px-4 py-3 outline-none focus:border-orange-500"
            />
          </div>

          <div>
            <label for="product-category" class="mb-2 block text-sm font-medium">
              Kategorija
            </label>

            <select
              id="product-category"
              v-model="productForm.category_id"
              required
              class="w-full rounded-xl border border-stone-200 bg-white px-4 py-3 outline-none focus:border-orange-500"
            >
              <option value="" disabled>Odaberi kategoriju</option>

              <option
                v-for="category in restaurant?.categories ?? []"
                :key="category.id"
                :value="category.id"
              >
                {{ category.name }}
              </option>
            </select>
          </div>

          <div>
            <label for="product-description" class="mb-2 block text-sm font-medium">
              Opis proizvoda
            </label>

            <textarea
              id="product-description"
              v-model="productForm.description"
              rows="3"
              placeholder="Sastojci i opis proizvoda..."
              class="w-full resize-none rounded-xl border border-stone-200 px-4 py-3 outline-none focus:border-orange-500"
            ></textarea>
          </div>

          <div>
            <label for="product-price" class="mb-2 block text-sm font-medium">
              Cijena (€)
            </label>

            <input
              id="product-price"
              v-model="productForm.price"
              type="number"
              min="0.01"
              max="99999999.99"
              step="0.01"
              required
              placeholder="10.50"
              class="w-full rounded-xl border border-stone-200 px-4 py-3 outline-none focus:border-orange-500"
            />
          </div>

          <div v-if="currentImageUrl">

            <p class="mb-2 text-sm font-medium">
              Trenutačna fotografija
            </p>

            <img
              :src="currentImageUrl"
              alt="Trenutačna fotografija proizvoda"
              class="h-28 w-28 rounded-xl object-cover"
            />

          </div>

          <div>
            <label for="product-image" class="mb-2 block text-sm font-medium">
              {{ currentImageUrl
                ? 'Promijeni fotografiju (neobavezno)'
                : 'Fotografija proizvoda (neobavezno)' }}
            </label>

            <input
              id="product-image"
              type="file"
              accept="image/jpeg,image/png,image/webp"
              @change="handleImageChange"
              class="block w-full rounded-xl border border-stone-200 bg-white p-3 text-sm file:mr-4 file:rounded-lg file:border-0 file:bg-orange-50 file:px-4 file:py-2 file:font-medium file:text-orange-600"
            />

            <p class="mt-2 text-xs text-stone-400">
              JPG, PNG ili WebP. Maksimalno 5 MB.
            </p>

            <p v-if="selectedImage" class="mt-2 text-sm text-orange-600">
              Odabrana fotografija: {{ selectedImage.name }}
            </p>
          </div>

          <p v-if="formError" role="alert" class="text-sm text-red-600">
            {{ formError }}
          </p>

          <div class="flex gap-3 pt-2">

            <button
              type="button"
              @click="closeProductForm"
              :disabled="saving"
              class="flex-1 rounded-xl border border-stone-200 px-4 py-3 font-medium hover:bg-stone-50 disabled:opacity-50"
            >
              Odustani
            </button>

            <button
              type="submit"
              :disabled="saving"
              class="flex-1 rounded-xl bg-orange-500 px-4 py-3 font-semibold text-white hover:bg-orange-600 disabled:opacity-50"
            >
              {{
                saving
                  ? 'Spremanje...'
                  : editingProductId !== null
                    ? 'Spremi promjene'
                    : 'Dodaj proizvod'
              }}
            </button>

          </div>
        </form>
      </div>
    </div>

    <!-- MODAL KATEGORIJA -->

    <div
      v-if="showCategoryForm"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="category-modal-title"
        class="w-full max-w-md rounded-3xl bg-white p-6 shadow-xl"
      >
        <div class="mb-6 flex items-center justify-between">

          <h3 id="category-modal-title" class="text-2xl font-bold">
            {{ editingCategoryId !== null ? 'Uredi kategoriju' : 'Nova kategorija' }}
          </h3>

          <button
            type="button"
            @click="closeCategoryForm"
            :disabled="categorySaving"
            aria-label="Zatvori obrazac"
            class="text-2xl text-stone-400 disabled:opacity-50"
          >
            &times;
          </button>

        </div>

        <form @submit.prevent="saveCategory" class="space-y-5">

          <div>
            <label for="category-name" class="mb-2 block text-sm font-medium">
              Naziv kategorije
            </label>

            <input
              id="category-name"
              v-model="categoryName"
              type="text"
              required
              maxlength="100"
              placeholder="npr. Deserti"
              class="w-full rounded-xl border border-stone-200 px-4 py-3 outline-none focus:border-orange-500"
            />
          </div>

          <p v-if="categoryError" role="alert" class="text-sm text-red-600">
            {{ categoryError }}
          </p>

          <div class="flex gap-3">

            <button
              type="button"
              @click="closeCategoryForm"
              :disabled="categorySaving"
              class="flex-1 rounded-xl border border-stone-200 px-4 py-3 font-medium disabled:opacity-50"
            >
              Odustani
            </button>

            <button
              type="submit"
              :disabled="categorySaving"
              class="flex-1 rounded-xl bg-orange-500 px-4 py-3 font-semibold text-white hover:bg-orange-600 disabled:opacity-50"
            >
              {{ categorySaving ? 'Spremanje...' : 'Spremi' }}
            </button>

          </div>
        </form>
      </div>
    </div>

  </div>
</template>