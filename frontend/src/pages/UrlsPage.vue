<template>
  <q-page padding>
    <div class="text-h5 q-mb-md">URLs</div>

    <q-card flat bordered class="q-mb-md">
      <q-card-section>
        <div class="text-subtitle2 q-mb-sm">Add URLs</div>
        <div class="row q-gutter-sm">
          <q-input v-model="newCategory" label="Category" dense outlined class="col-2" />
          <q-input v-model="newUrls" label="URLs" type="textarea" dense outlined class="col" rows="4" />
        </div>
        <q-btn class="q-mt-sm" label="Add" color="primary" :loading="addLoading" @click="addUrls" />
      </q-card-section>
    </q-card>

    <div class="row q-gutter-sm q-mb-md">
      <q-select v-model="filterCategory" :options="['', ...categories]" label="Filter by category" dense outlined
        clearable style="min-width:200px" @update:model-value="onFilterChange" />
    </div>

    <q-table :rows="rows" :columns="columns" row-key="id" v-model:pagination="pagination" :loading="loading"
      @request="onRequest" dense flat bordered>
      <template #body-cell-url="props">
        <q-td :props="props">
          <a :href="props.row.url" target="_blank" class="text-primary">{{ props.row.url }}</a>
        </q-td>
      </template>
      <template #body-cell-added_at="props">
        <q-td :props="props">{{ new Date(props.row.added_at * 1000).toLocaleDateString() }}</q-td>
      </template>
      <template #body-cell-validity_score="props">
        <q-td :props="props">
          <span
            :class="props.row.validity_score > 0 ? 'text-positive' : props.row.validity_score < 0 ? 'text-negative' : ''"
            style="cursor:default; text-decoration:underline dotted">
            {{ (props.row.validity_score as number).toFixed(2) }}
            <q-tooltip max-width="320px">
              <div v-if="props.row.best_download_score != null" class="q-mb-xs">
                <span :class="(props.row.best_download_score ?? 0) >= 0 ? 'text-positive' : 'text-negative'">
                  {{ (props.row.best_download_score ?? 0) >= 0 ? '+' : '' }}{{ (props.row.best_download_score ?? 0).toFixed(2) }}
                </span>
                &nbsp;Best download score
                <span v-if="props.row.best_download_id != null" class="text-grey-4 q-ml-xs">(download #{{ props.row.best_download_id }})</span>
              </div>
              <div v-for="r in props.row.validity_reason ?? []" :key="r.text" class="q-mb-xs">
                <span :class="r.score >= 0 ? 'text-positive' : 'text-negative'">{{ r.score >= 0 ? '+' : '' }}{{
                  r.score.toFixed(2) }}</span>
                &nbsp;{{ r.text }}
              </div>
              <div v-if="props.row.best_download_score == null && !props.row.validity_reason?.length"
                class="text-grey-4">No score data</div>
            </q-tooltip>
          </span>
        </q-td>
      </template>
      <template #body-cell-validity_score_abs="props">
        <q-td :props="props">{{ Math.abs(props.row.validity_score).toFixed(2) }}</q-td>
      </template>
      <template #body-cell-download_count="props">
        <q-td :props="props">
          <router-link :to="`/downloads?url_id=${props.row.id}`" class="text-primary">
            {{ props.row.download_count }}
          </router-link>
        </q-td>
      </template>
      <template #body-cell-parse_count="props">
        <q-td :props="props">
          <router-link :to="`/articles?url_id=${props.row.id}`" class="text-primary">
            {{ props.row.parse_count }}
          </router-link>
        </q-td>
      </template>
      <template #body-cell-human_valid="props">
        <q-td :props="props">
          <q-btn-group flat>
            <q-btn dense icon="thumb_up" :color="props.row.human_valid === true ? 'positive' : 'grey'"
              @click="setHumanValid(props.row, true)" />
            <q-btn dense icon="question_mark" :color="props.row.human_valid === null ? 'primary' : 'grey'"
              @click="setHumanValid(props.row, null)" />
            <q-btn dense icon="thumb_down" :color="props.row.human_valid === false ? 'negative' : 'grey'"
              @click="setHumanValid(props.row, false)" />
          </q-btn-group>
        </q-td>
      </template>
    </q-table>
  </q-page>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue';
import { useQuasar, type QTableProps } from 'quasar';
import * as api from '../api';
import type { UrlRow } from '../api';

const $q = useQuasar();
const rows = ref<UrlRow[]>([]);
const categories = ref<string[]>([]);
const loading = ref(false);
const addLoading = ref(false);
const newCategory = ref('');
const newUrls = ref('');
const filterCategory = ref('');

const columns: QTableProps['columns'] = [
  { name: 'id', label: 'ID', field: 'id', align: 'right', sortable: true },
  { name: 'url', label: 'URL', field: 'url', align: 'left', sortable: true, style: 'max-width:320px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap' },
  { name: 'category', label: 'Category', field: 'category', align: 'left', sortable: true },
  { name: 'added_at', label: 'Added', field: 'added_at', align: 'right', sortable: true },
  { name: 'validity_score', label: 'Score', field: 'validity_score', align: 'right', sortable: true },
  { name: 'validity_score_abs', label: '|Score|', field: (row: UrlRow) => Math.abs(row.validity_score), align: 'right', sortable: true },
  { name: 'download_count', label: 'DLs', field: 'download_count', align: 'right', sortable: false },
  { name: 'parse_count', label: 'Parses', field: 'parse_count', align: 'right', sortable: false },
  { name: 'human_valid', label: 'Human', field: 'human_valid', align: 'center', sortable: false },
];

const pagination = ref({ page: 1, rowsPerPage: 25, rowsNumber: 0, sortBy: 'id', descending: true });

async function loadCategories() {
  try { categories.value = await api.getCategories(); } catch { /* ignore */ }
}

async function load(page: number, rowsPerPage: number, sortBy: string | null, descending: boolean) {
  loading.value = true;
  try {
    const data = await api.getUrls({
      page, page_size: rowsPerPage,
      category: filterCategory.value || undefined,
      sort_by: sortBy ?? 'id',
      sort_desc: descending,
    });
    rows.value = data.urls;
    pagination.value = { page, rowsPerPage, rowsNumber: data.total, sortBy: sortBy ?? 'id', descending };
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  } finally { loading.value = false; }
}

function onRequest(props: { pagination: { page: number; rowsPerPage: number; sortBy: string | null; descending: boolean } }) {
  void load(props.pagination.page, props.pagination.rowsPerPage, props.pagination.sortBy, props.pagination.descending);
}

function onFilterChange() { void load(1, pagination.value.rowsPerPage, pagination.value.sortBy, pagination.value.descending); }

async function addUrls() {
  const urlRegex = /(\b(https?):\/\/[-A-Z0-9+&@#/%?=~_|!:,.;]*[-A-Z0-9+&@#/%=~_|])/ig;
  const urlList = newUrls.value.matchAll(urlRegex).map(u => u[0].trim()).filter(Boolean).toArray();
  if (!urlList.length || !newCategory.value.trim()) {
    $q.notify({ type: 'warning', message: 'Enter at least one URL and a category' });
    return;
  }
  addLoading.value = true;
  try {
    const r = await api.addUrls(urlList, newCategory.value.trim());
    $q.notify({ type: 'positive', message: `Added ${r.added}, skipped ${r.skipped}` });
    newUrls.value = '';
    await loadCategories();
    void load(1, pagination.value.rowsPerPage, pagination.value.sortBy, pagination.value.descending);
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  } finally { addLoading.value = false; }
}

async function setHumanValid(row: UrlRow, value: boolean | null) {
  try {
    await api.patchUrl(row.id, value);
    row.human_valid = value;
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  }
}

onMounted(() => { void loadCategories(); void load(1, 25, 'id', true); });
</script>
