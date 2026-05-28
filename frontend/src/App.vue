<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Boxes,
  CheckCircle2,
  Clock3,
  Loader2,
  LogIn,
  LogOut,
  PackageSearch,
  Search,
  UserRound,
  Warehouse
} from "@lucide/vue";
import { ApiError, getCurrentUser, login, refreshAccessToken, searchItems } from "./api";
import type { AuthUser, FilterCondition, Item, SearchResponse } from "./types";

const TOKEN_KEY = "scm_access_token";
const REFRESH_TOKEN_KEY = "scm_refresh_token";

const username = ref("");
const password = ref("");
const accessToken = ref<string | null>(sessionStorage.getItem(TOKEN_KEY));
const refreshToken = ref<string | null>(sessionStorage.getItem(REFRESH_TOKEN_KEY));
const currentUser = ref<AuthUser | null>(null);
const loginError = ref("");
const searchError = ref("");
const loginLoading = ref(false);
const searchLoading = ref(false);
const items = ref<Item[]>([]);

const statusFilter = ref("");
const warehouseFilter = ref("");
const skuFilter = ref("");
const page = ref(1);
const pageSize = ref<number | string>(50);
const totalItems = ref(0);
const totalPages = ref(0);
const sortBy = ref<FilterCondition["field"]>("id");
const sortDir = ref<"asc" | "desc">("asc");

const isAuthenticated = computed(() => Boolean(accessToken.value));
const displayUser = computed(() => {
  return currentUser.value?.username ?? username.value.trim() ?? "";
});
const resultStats = computed(() => {
  const pending = items.value.filter((item) => item.status.toLowerCase() === "pending").length;
  const done = items.value.filter((item) => item.status.toLowerCase() === "done").length;
  const warehouses = new Set(items.value.map((item) => item.warehouse_id)).size;

  return {
    total: totalItems.value,
    pending,
    done,
    warehouses
  };
});
const statusBreakdown = computed(() => {
  const total = Math.max(resultStats.value.total, 1);
  const pending = resultStats.value.pending;
  const done = resultStats.value.done;
  const other = Math.max(resultStats.value.total - pending - done, 0);

  return [
    { name: "pending", count: pending, percent: Math.round((pending / total) * 100) },
    { name: "done", count: done, percent: Math.round((done / total) * 100) },
    { name: "other", count: other, percent: Math.round((other / total) * 100) }
  ].filter((entry) => entry.count > 0 || entry.name !== "other");
});
const warehouseBreakdown = computed(() => {
  const counts = new Map<number, number>();
  for (const item of items.value) {
    counts.set(item.warehouse_id, (counts.get(item.warehouse_id) ?? 0) + 1);
  }

  const maxCount = Math.max(...counts.values(), 1);
  return [...counts.entries()]
    .sort(([left], [right]) => left - right)
    .map(([warehouseId, count]) => ({
      warehouseId,
      count,
      percent: Math.round((count / maxCount) * 100)
    }));
});
const latestItem = computed(() => {
  return [...items.value].sort(
    (left, right) => new Date(right.created_at).getTime() - new Date(left.created_at).getTime()
  )[0];
});

function storeTokens(tokens: { access_token: string; refresh_token: string }): void {
  accessToken.value = tokens.access_token;
  refreshToken.value = tokens.refresh_token;
  sessionStorage.setItem(TOKEN_KEY, tokens.access_token);
  sessionStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
}

function clearSession(message = ""): void {
  accessToken.value = null;
  refreshToken.value = null;
  currentUser.value = null;
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(REFRESH_TOKEN_KEY);
  password.value = "";
  items.value = [];
  totalItems.value = 0;
  totalPages.value = 0;
  searchError.value = "";
  loginError.value = message;
}

function buildFilters(): FilterCondition[] | null {
  const filters: FilterCondition[] = [];
  const status = statusFilter.value.trim();
  const warehouse = warehouseFilter.value.trim();
  const sku = skuFilter.value.trim();

  if (status) {
    filters.push({ field: "status", op: "=", value: status });
  }

  if (warehouse) {
    const warehouseId = Number(warehouse);
    if (!Number.isInteger(warehouseId)) {
      searchError.value = "warehouse_id debe ser un numero entero.";
      return null;
    }
    filters.push({ field: "warehouse_id", op: "=", value: warehouseId });
  }

  if (sku) {
    filters.push({ field: "sku", op: "like", value: `${sku}%` });
  }

  return filters;
}

function buildPageSize(): number | null {
  const normalizedPageSize = Number(pageSize.value);
  if (!Number.isInteger(normalizedPageSize) || normalizedPageSize < 1 || normalizedPageSize > 500) {
    searchError.value = "page_size debe estar entre 1 y 500.";
    return null;
  }
  return normalizedPageSize;
}

async function refreshSession(): Promise<boolean> {
  if (!refreshToken.value) {
    return false;
  }

  try {
    const tokens = await refreshAccessToken(refreshToken.value);
    storeTokens(tokens);
    return true;
  } catch {
    return false;
  }
}

async function loadCurrentUser(): Promise<boolean> {
  if (!accessToken.value) {
    return false;
  }

  try {
    currentUser.value = await getCurrentUser(accessToken.value);
    return true;
  } catch (error) {
    if (error instanceof ApiError && error.status === 401 && (await refreshSession())) {
      try {
        currentUser.value = await getCurrentUser(accessToken.value as string);
        return true;
      } catch {
        return false;
      }
    }
    return false;
  }
}

function applySearchResponse(response: SearchResponse): void {
  items.value = response.items;
  page.value = response.page;
  pageSize.value = response.page_size;
  totalItems.value = response.total_items;
  totalPages.value = response.total_pages;
  sortBy.value = response.sort_by;
  sortDir.value = response.sort_dir;
}

async function handleLogin(): Promise<void> {
  loginError.value = "";
  loginLoading.value = true;

  try {
    const tokenPair = await login(username.value, password.value);
    storeTokens(tokenPair);
    await loadCurrentUser();
    page.value = 1;
    await handleSearch();
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      loginError.value = "Usuario o contrasena invalidos.";
    } else {
      loginError.value = error instanceof Error ? error.message : "No se pudo iniciar sesion.";
    }
  } finally {
    loginLoading.value = false;
  }
}

async function handleSearch(): Promise<void> {
  if (!accessToken.value) {
    clearSession("La sesion no esta disponible.");
    return;
  }

  searchError.value = "";
  const filters = buildFilters();
  if (!filters) {
    return;
  }
  const normalizedPageSize = buildPageSize();
  if (!normalizedPageSize) {
    return;
  }

  searchLoading.value = true;
  try {
    const response = await searchItems(accessToken.value, {
      filters,
      page: page.value,
      page_size: normalizedPageSize,
      sort_by: sortBy.value,
      sort_dir: sortDir.value
    });
    applySearchResponse(response);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401 && (await refreshSession())) {
      try {
        const response = await searchItems(accessToken.value as string, {
          filters,
          page: page.value,
          page_size: normalizedPageSize,
          sort_by: sortBy.value,
          sort_dir: sortDir.value
        });
        applySearchResponse(response);
        await loadCurrentUser();
        return;
      } catch {
        clearSession("La sesion ha caducado. Inicia sesion de nuevo.");
        return;
      }
    }
    if (error instanceof ApiError && error.status === 401) {
      clearSession("La sesion ha caducado. Inicia sesion de nuevo.");
    } else {
      searchError.value = error instanceof Error ? error.message : "No se pudo buscar items.";
    }
  } finally {
    searchLoading.value = false;
  }
}

function submitSearch(): void {
  page.value = 1;
  void handleSearch();
}

function changePage(nextPage: number): void {
  if (nextPage < 1 || (totalPages.value > 0 && nextPage > totalPages.value)) {
    return;
  }
  page.value = nextPage;
  void handleSearch();
}

function handleLogout(): void {
  clearSession();
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat("es-ES", {
    dateStyle: "medium",
    timeStyle: "short"
  }).format(new Date(value));
}

function statusClass(status: string): string {
  return `status-${status.toLowerCase().replace(/[^a-z0-9_-]/g, "-")}`;
}

function percentStyle(percent: number): Record<string, string> {
  return { width: `${Math.max(percent, 4)}%` };
}

onMounted(() => {
  if (accessToken.value) {
    void (async () => {
      if (await loadCurrentUser()) {
        await handleSearch();
      } else {
        clearSession("La sesion ha caducado. Inicia sesion de nuevo.");
      }
    })();
  }
});
</script>

<template>
  <main class="page">
    <section v-if="!isAuthenticated" class="login-shell" aria-labelledby="login-title">
      <form class="login-card" @submit.prevent="handleLogin">
        <div class="brand-mark">
          <PackageSearch :size="30" aria-hidden="true" />
        </div>
        <h1 id="login-title">WMS Items</h1>

        <label>
          Usuario
          <input v-model="username" name="username" autocomplete="username" required />
        </label>

        <label>
          Contrasena
          <input
            v-model="password"
            name="password"
            type="password"
            autocomplete="current-password"
            required
          />
        </label>

        <p v-if="loginError" class="alert" role="alert">
          <AlertTriangle :size="18" aria-hidden="true" />
          {{ loginError }}
        </p>

        <button class="primary-button" type="submit" :disabled="loginLoading">
          <Loader2 v-if="loginLoading" class="spin" :size="18" aria-hidden="true" />
          <LogIn v-else :size="18" aria-hidden="true" />
          Entrar
        </button>
      </form>
    </section>

    <section v-else class="app-shell" aria-labelledby="items-title">
      <header class="topbar">
        <div class="brand-row">
          <div class="brand-mark small">
            <PackageSearch :size="24" aria-hidden="true" />
          </div>
          <div>
            <p>WMS</p>
            <h1 id="items-title">Items</h1>
          </div>
        </div>

        <div class="session-actions">
          <span class="user-chip">
            <UserRound :size="17" aria-hidden="true" />
            {{ displayUser }}
          </span>
          <button class="secondary-button" type="button" title="Cerrar sesion" @click="handleLogout">
            <LogOut :size="18" aria-hidden="true" />
            Cerrar sesion
          </button>
        </div>
      </header>

      <section class="controls-panel" aria-label="Filtros">
        <div class="controls-title">
          <Search :size="18" aria-hidden="true" />
          <span>Filtros</span>
        </div>
        <div class="filters-grid">
          <label>
            Status
            <input v-model="statusFilter" placeholder="ej. pending" />
          </label>

          <label>
            warehouse_id
            <input v-model="warehouseFilter" inputmode="numeric" placeholder="ej. 1" />
          </label>

          <label>
            SKU
            <input v-model="skuFilter" placeholder="prefijo A" />
          </label>

          <label>
            page_size
            <input v-model.number="pageSize" type="number" min="1" max="500" />
          </label>

          <label>
            Ordenar por
            <select v-model="sortBy" @change="submitSearch">
              <option value="id">id</option>
              <option value="sku">sku</option>
              <option value="status">status</option>
              <option value="warehouse_id">warehouse_id</option>
              <option value="created_at">created_at</option>
            </select>
          </label>

          <label>
            Direccion
            <select v-model="sortDir" @change="submitSearch">
              <option value="asc">asc</option>
              <option value="desc">desc</option>
            </select>
          </label>
        </div>

        <button class="primary-button search-button" type="button" :disabled="searchLoading" @click="submitSearch">
          <Loader2 v-if="searchLoading" class="spin" :size="18" aria-hidden="true" />
          <Search v-else :size="18" aria-hidden="true" />
          Buscar items
        </button>
      </section>

      <section class="summary-strip" aria-label="Resumen de resultados">
        <div class="summary-item">
          <Boxes :size="18" aria-hidden="true" />
          <span>Total</span>
          <strong>{{ resultStats.total }}</strong>
        </div>
        <div class="summary-item accent-pending">
          <Clock3 :size="18" aria-hidden="true" />
          <span>Pendientes</span>
          <strong>{{ resultStats.pending }}</strong>
        </div>
        <div class="summary-item accent-done">
          <CheckCircle2 :size="18" aria-hidden="true" />
          <span>Completados</span>
          <strong>{{ resultStats.done }}</strong>
        </div>
        <div class="summary-item accent-warehouse">
          <Warehouse :size="18" aria-hidden="true" />
          <span>Almacenes</span>
          <strong>{{ resultStats.warehouses }}</strong>
        </div>
      </section>

      <section class="ops-board" aria-label="Panel operativo">
        <article class="ops-card status-mix">
          <header>
            <div>
              <p>Estado operativo</p>
              <h2>Mix status</h2>
            </div>
            <Activity :size="22" aria-hidden="true" />
          </header>

          <div class="mix-bars">
            <div v-for="entry in statusBreakdown" :key="entry.name" class="mix-row">
              <div class="mix-label">
                <span>{{ entry.name }}</span>
                <strong>{{ entry.count }}</strong>
              </div>
              <div class="mix-track">
                <span class="mix-fill" :class="statusClass(entry.name)" :style="percentStyle(entry.percent)" />
              </div>
            </div>
          </div>
        </article>

        <article class="ops-card warehouse-map">
          <header>
            <div>
              <p>Distribucion</p>
              <h2>Almacenes</h2>
            </div>
            <BarChart3 :size="22" aria-hidden="true" />
          </header>

          <div v-if="warehouseBreakdown.length" class="warehouse-bars">
            <div v-for="entry in warehouseBreakdown" :key="entry.warehouseId" class="warehouse-row">
              <span>WH-{{ entry.warehouseId }}</span>
              <div class="warehouse-track">
                <span :style="percentStyle(entry.percent)" />
              </div>
              <strong>{{ entry.count }}</strong>
            </div>
          </div>
          <div v-else class="mini-empty">Sin almacenes</div>
        </article>

        <article class="ops-card latest-ticket">
          <header>
            <div>
              <p>Ultima lectura</p>
              <h2>{{ latestItem?.sku ?? "Sin items" }}</h2>
            </div>
            <PackageSearch :size="22" aria-hidden="true" />
          </header>

          <div v-if="latestItem" class="ticket-body">
            <span class="status-pill" :class="statusClass(latestItem.status)">
              {{ latestItem.status }}
            </span>
            <div class="ticket-meta">
              <span>WH-{{ latestItem.warehouse_id }}</span>
              <span>{{ formatDate(latestItem.created_at) }}</span>
            </div>
          </div>
          <div v-else class="mini-empty">Sin movimientos</div>
        </article>
      </section>

      <p v-if="searchError" class="alert" role="alert">
        <AlertTriangle :size="18" aria-hidden="true" />
        {{ searchError }}
      </p>

      <section class="table-panel" aria-live="polite">
        <div class="table-header">
          <h2>Resultados</h2>
          <span>{{ totalItems }} items</span>
        </div>

        <div v-if="searchLoading" class="loading-state">
          <Loader2 class="spin" :size="22" aria-hidden="true" />
          Buscando
        </div>

        <div v-else-if="items.length" class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>SKU</th>
                <th>Status</th>
                <th>warehouse_id</th>
                <th>created_at</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in items" :key="item.id">
                <td>{{ item.id }}</td>
                <td>{{ item.sku }}</td>
                <td>
                  <span class="status-pill" :class="statusClass(item.status)">{{ item.status }}</span>
                </td>
                <td>{{ item.warehouse_id }}</td>
                <td>{{ formatDate(item.created_at) }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-else class="empty-state">
          <PackageSearch :size="28" aria-hidden="true" />
          Sin resultados para estos filtros
        </div>

        <footer v-if="!searchLoading && totalPages" class="pager">
          <button class="secondary-button" type="button" :disabled="page <= 1" @click="changePage(page - 1)">
            Anterior
          </button>
          <span>Pagina {{ page }} de {{ totalPages }}</span>
          <button
            class="secondary-button"
            type="button"
            :disabled="page >= totalPages"
            @click="changePage(page + 1)"
          >
            Siguiente
          </button>
        </footer>
      </section>
    </section>
  </main>
</template>
