<template>
  <q-page padding>
    <div class="text-h5 q-mb-md">Articles</div>

    <div class="row q-gutter-sm q-mb-md items-end">
      <q-input v-model="searchText" label="Search text" dense outlined clearable class="col-4" @keyup.enter="onFilterChange" />
      <q-select
        v-model="filterCategory"
        :options="['', ...categories]"
        label="Category" dense outlined clearable style="min-width:180px"
        @update:model-value="onFilterChange"
      />
      <q-btn label="Search" icon="search" color="primary" dense @click="onFilterChange" />
      <q-space />
      <q-btn label="Rerank" icon="refresh" :color="keywordsSinceRerank > 0 ? 'warning' : 'primary'" dense
        :loading="rerankLoading" @click="rerank" />
    </div>

    <q-banner v-if="keywordsSinceRerank > 5" class="bg-warning text-white q-mb-md" rounded>
      {{ keywordsSinceRerank }} keywords added since last rerank. Scores may be out of date.
      <template #action>
        <q-btn flat label="Rerank now" :loading="rerankLoading" @click="rerank" />
      </template>
    </q-banner>

    <q-table
      :rows="rows" :columns="columns" row-key="id"
      v-model:pagination="pagination" :loading="loading"
      @request="onRequest" @row-click="onRowClick"
      dense flat bordered
    >
      <template #body-cell-validity_score="props">
        <q-td :props="props">
          <span :class="props.row.validity_score > 0 ? 'text-positive' : props.row.validity_score < 0 ? 'text-negative' : ''"
            style="cursor:default; text-decoration:underline dotted">
            {{ (props.row.validity_score as number).toFixed(2) }}
            <q-tooltip max-width="320px">
              <div v-if="props.row.validity_reason?.length">
                <div v-for="r in props.row.validity_reason" :key="r.text" class="q-mb-xs">
                  <span :class="r.score >= 0 ? 'text-positive' : 'text-negative'">{{ r.score >= 0 ? '+' : '' }}{{ r.score.toFixed(2) }}</span>
                  &nbsp;{{ r.text }}
                </div>
              </div>
              <div v-else class="text-grey-4">No scoring reasons recorded</div>
            </q-tooltip>
          </span>
        </q-td>
      </template>
      <template #body-cell-validity_score_abs="props">
        <q-td :props="props">{{ Math.abs(props.row.validity_score).toFixed(2) }}</q-td>
      </template>
      <template #body-cell-parsed_at="props">
        <q-td :props="props">{{ new Date((props.row.parsed_at as number) * 1000).toLocaleDateString() }}</q-td>
      </template>
      <template #body-cell-url_id="props">
        <q-td :props="props">
          <router-link :to="`/downloads?url_id=${props.row.url_id}`" class="text-primary">#{{ props.row.url_id }}</router-link>
        </q-td>
      </template>
      <template #body-cell-download_id="props">
        <q-td :props="props">
          <router-link :to="`/downloads?url_id=${props.row.url_id}`" class="text-primary">#{{ props.row.download_id }}</router-link>
        </q-td>
      </template>
    </q-table>
  </q-page>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue';
import { useRouter, useRoute } from 'vue-router';
import { useQuasar, type QTableProps } from 'quasar';
import * as api from '../api';
import type { ArticleRow } from '../api';
import { useKeywordCounter } from '../useKeywordCounter';

const $q = useQuasar();
const router = useRouter();
const route = useRoute();
const rows = ref<ArticleRow[]>([]);
const categories = ref<string[]>([]);
const loading = ref(false);
const rerankLoading = ref(false);
const searchText = ref('');
const filterCategory = ref('');
const filterUrlId = ref<number | undefined>(undefined);
const filterDownloadId = ref<number | undefined>(undefined);

const { keywordsSinceRerank, reset: resetKeywordCounter } = useKeywordCounter();

const columns: QTableProps['columns'] = [
  { name: 'id', label: 'ID', field: 'id', align: 'right', sortable: true },
  { name: 'title', label: 'Title', field: 'title', align: 'left', sortable: false, style: 'max-width:260px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap' },
  { name: 'url', label: 'URL', field: 'url', align: 'left', sortable: false, style: 'max-width:280px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap' },
  { name: 'category', label: 'Category', field: 'category', align: 'left', sortable: true },
  { name: 'parsed_at', label: 'Parsed', field: 'parsed_at', align: 'right', sortable: true },
  { name: 'validity_score', label: 'Score', field: 'validity_score', align: 'right', sortable: true },
  { name: 'validity_score_abs', label: '|Score|', field: (row: ArticleRow) => Math.abs(row.validity_score), align: 'right', sortable: true },
  { name: 'url_id', label: 'URL', field: 'url_id', align: 'right', sortable: false },
  { name: 'download_id', label: 'DL', field: 'download_id', align: 'right', sortable: false },
];

const pagination = ref({ page: 1, rowsPerPage: 25, rowsNumber: 0, sortBy: 'id', descending: true });

function syncToQuery(page: number, rowsPerPage: number, sortBy: string, descending: boolean) {
  void router.replace({ query: {
    page: String(page),
    page_size: String(rowsPerPage),
    sort: sortBy,
    desc: descending ? '1' : '0',
    search: searchText.value || undefined,
    category: filterCategory.value || undefined,
  }});
}

async function load(page: number, rowsPerPage: number, sortBy: string | null, descending: boolean) {
  loading.value = true;
  const resolvedSort = sortBy ?? 'id';
  syncToQuery(page, rowsPerPage, resolvedSort, descending);
  try {
    const data = await api.getArticles({
      page, page_size: rowsPerPage,
      category: filterCategory.value || undefined,
      search: searchText.value || undefined,
      url_id: filterUrlId.value,
      download_id: filterDownloadId.value,
      sort_by: resolvedSort,
      sort_desc: descending,
    });
    rows.value = data.articles;
    pagination.value = { page, rowsPerPage, rowsNumber: data.total, sortBy: resolvedSort, descending };
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  } finally { loading.value = false; }
}

function onRequest(props: { pagination: { page: number; rowsPerPage: number; sortBy: string | null; descending: boolean } }) {
  void load(props.pagination.page, props.pagination.rowsPerPage, props.pagination.sortBy, props.pagination.descending);
}

function onFilterChange() { void load(1, pagination.value.rowsPerPage, pagination.value.sortBy, pagination.value.descending); }

function onRowClick(_: Event, row: ArticleRow) {
  void router.push(`/articles/${row.id}`);
}

async function rerank() {
  rerankLoading.value = true;
  try {
    await api.startRerank();
    resetKeywordCounter();
    $q.notify({ type: 'positive', message: 'Rerank job started' });
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  } finally { rerankLoading.value = false; }
}

onMounted(() => {
  api.getCategories().then(c => { categories.value = c; }).catch(() => {});
  const q = route.query;
  const page = q.page ? Number(q.page) : 1;
  const pageSize = q.page_size ? Number(q.page_size) : 25;
  const sortBy = (q.sort as string) || 'id';
  const descending = q.desc !== '0';
  searchText.value = (q.search as string) || '';
  filterCategory.value = (q.category as string) || '';
  if (q.url_id) filterUrlId.value = Number(q.url_id);
  if (q.download_id) filterDownloadId.value = Number(q.download_id);
  void load(page, pageSize, sortBy, descending);
});
</script>
