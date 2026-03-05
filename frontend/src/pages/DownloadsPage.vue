<template>
  <q-page padding>
    <div class="text-h5 q-mb-md">Downloads</div>

    <!-- Filters -->
    <div class="row q-gutter-sm q-mb-md">
      <q-select v-model="filterCategory" :options="['', ...categories]" label="Filter by category" dense outlined
        clearable style="min-width:200px" @update:model-value="onFilterChange" />
      <q-select v-model="filterMode" :options="['', ...modes]" label="Filter by mode" dense outlined
        clearable style="min-width:160px" @update:model-value="onFilterChange" />
    </div>

    <!-- Two-panel layout -->
    <div class="row q-gutter-md" style="align-items: flex-start">
      <!-- Table -->
      <div :class="selectedRow ? 'col' : 'col-12'">
        <q-table :rows="rows" :columns="columns" row-key="id" v-model:pagination="pagination" :loading="loading"
          @request="onRequest" @row-click="onRowClick" dense flat bordered>
          <template #body-cell-url="props">
            <q-td :props="props">
              <a :href="props.row.url" target="_blank" class="text-primary">{{ props.row.url }}</a>
            </q-td>
          </template>
          <template #body-cell-http_status="props">
            <q-td :props="props">
              <span v-if="props.row.http_status !== null"
                :class="props.row.http_status >= 200 && props.row.http_status < 300 ? 'text-positive' : 'text-negative'">
                {{ props.row.http_status }}
              </span>
              <span v-else class="text-grey">—</span>
            </q-td>
          </template>
          <template #body-cell-downloaded_at="props">
            <q-td :props="props">{{ new Date(props.row.downloaded_at * 1000).toLocaleString() }}</q-td>
          </template>
          <template #body-cell-validity_score="props">
            <q-td :props="props">
              <span
                :class="props.row.validity_score > 0 ? 'text-positive' : props.row.validity_score < 0 ? 'text-negative' : ''"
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
          <template #body-cell-url_id="props">
            <q-td :props="props">
              <router-link :to="`/downloads?url_id=${props.row.url_id}`" class="text-primary">
                #{{ props.row.url_id }}
              </router-link>
            </q-td>
          </template>
          <template #body-cell-parse_count="props">
            <q-td :props="props">
              <router-link :to="`/articles?download_id=${props.row.id}`" class="text-primary">
                {{ props.row.parse_count }}
              </router-link>
            </q-td>
          </template>
          <template #body-cell-human_valid="props">
            <q-td :props="props">
              <q-btn-group flat>
                <q-btn dense icon="thumb_up" :color="props.row.human_valid === true ? 'positive' : 'grey'"
                  @click.stop="setHumanValid(props.row, true)" />
                <q-btn dense icon="question_mark" :color="props.row.human_valid === null ? 'primary' : 'grey'"
                  @click.stop="setHumanValid(props.row, null)" />
                <q-btn dense icon="thumb_down" :color="props.row.human_valid === false ? 'negative' : 'grey'"
                  @click.stop="setHumanValid(props.row, false)" />
              </q-btn-group>
            </q-td>
          </template>
        </q-table>
      </div>

      <!-- Side panel -->
      <div v-if="selectedRow" style="width:42%; min-width:300px; max-width:700px">
        <q-card flat bordered>
          <q-card-section class="row items-center q-pb-none">
            <div class="text-subtitle1 col">Download #{{ selectedRow.id }}</div>
            <q-btn flat round dense icon="close" @click="selectedRow = null" />
          </q-card-section>

          <q-card-section>
            <div class="q-mb-xs"><b>URL:</b>
              <a :href="selectedRow.url" target="_blank" class="text-primary q-ml-xs">{{ selectedRow.url }}</a>
            </div>
            <div class="q-mb-xs"><b>Category:</b> {{ selectedRow.category }}</div>
            <div class="q-mb-xs"><b>Mode:</b> {{ selectedRow.mode }}</div>
            <div class="q-mb-xs"><b>Downloaded:</b>
              {{ new Date(selectedRow.downloaded_at * 1000).toLocaleString() }}
            </div>
            <div class="q-mb-xs"><b>HTTP status:</b>
              <span v-if="selectedRow.http_status !== null"
                :class="selectedRow.http_status >= 200 && selectedRow.http_status < 300 ? 'text-positive' : 'text-negative'">
                {{ selectedRow.http_status }}
              </span>
              <span v-else class="text-grey">—</span>
            </div>
            <div class="q-mb-xs"><b>Score:</b>
              <span :class="selectedRow.validity_score > 0 ? 'text-positive' : selectedRow.validity_score < 0 ? 'text-negative' : ''">
                {{ selectedRow.validity_score.toFixed(2) }}
              </span>
            </div>
            <div v-if="selectedRow.error" class="q-mb-xs text-negative"><b>Error:</b> {{ selectedRow.error }}</div>

            <!-- Validity reasons -->
            <div v-if="selectedRow.validity_reason?.length" class="q-mt-sm">
              <b>Validity reasons:</b>
              <q-list dense class="q-mt-xs">
                <q-item v-for="(r, i) in selectedRow.validity_reason" :key="i" dense>
                  <q-item-section>
                    <span :class="r.score >= 0 ? 'text-positive' : 'text-negative'">
                      [{{ r.score >= 0 ? '+' : '' }}{{ r.score.toFixed(2) }}] {{ r.text }}
                    </span>
                  </q-item-section>
                </q-item>
              </q-list>
            </div>

            <!-- human_valid -->
            <div class="q-mt-sm row items-center q-gutter-sm">
              <b>Human valid:</b>
              <q-btn-group flat>
                <q-btn dense icon="thumb_up" :color="selectedRow.human_valid === true ? 'positive' : 'grey'"
                  @click="setHumanValid(selectedRow!, true)" />
                <q-btn dense icon="question_mark" :color="selectedRow.human_valid === null ? 'primary' : 'grey'"
                  @click="setHumanValid(selectedRow!, null)" />
                <q-btn dense icon="thumb_down" :color="selectedRow.human_valid === false ? 'negative' : 'grey'"
                  @click="setHumanValid(selectedRow!, false)" />
              </q-btn-group>
            </div>
          </q-card-section>

          <!-- HTML content -->
          <q-separator />
          <q-card-section>
            <div class="text-subtitle2 q-mb-sm">HTML content</div>
            <div v-if="detailLoading" class="text-grey">Loading…</div>
            <div v-else-if="detail?.content === null || detail?.content === undefined" class="text-grey">No content stored.</div>
            <pre v-else
              style="font-family: monospace; font-size: 12px; overflow: auto; max-height: calc(100vh - 400px);
                     white-space: pre-wrap; word-break: break-all; background: #1e1e1e; color: #d4d4d4;
                     padding: 12px; border-radius: 4px; margin: 0">{{ detail.content }}</pre>
          </q-card-section>
        </q-card>
      </div>
    </div>
  </q-page>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue';
import { useRoute } from 'vue-router';
import { useQuasar, type QTableProps } from 'quasar';
import * as api from '../api';
import type { DownloadRow, DownloadDetail } from '../api';

const $q = useQuasar();
const route = useRoute();
const rows = ref<DownloadRow[]>([]);
const categories = ref<string[]>([]);
const modes = ref<string[]>(['direct', 'playwright']);
const loading = ref(false);
const filterCategory = ref('');
const filterMode = ref('');
const filterUrlId = ref<number | undefined>(undefined);
const selectedRow = ref<DownloadRow | null>(null);
const detail = ref<DownloadDetail | null>(null);
const detailLoading = ref(false);

const columns: QTableProps['columns'] = [
  { name: 'id', label: 'ID', field: 'id', align: 'right', sortable: true },
  { name: 'url', label: 'URL', field: 'url', align: 'left', sortable: false, style: 'max-width:280px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap' },
  { name: 'category', label: 'Category', field: 'category', align: 'left', sortable: true },
  { name: 'mode', label: 'Mode', field: 'mode', align: 'left', sortable: true },
  { name: 'http_status', label: 'HTTP', field: 'http_status', align: 'right', sortable: true },
  { name: 'downloaded_at', label: 'Downloaded', field: 'downloaded_at', align: 'right', sortable: true },
  { name: 'validity_score', label: 'Score', field: 'validity_score', align: 'right', sortable: true },
  { name: 'validity_score_abs', label: '|Score|', field: (row: DownloadRow) => Math.abs(row.validity_score), align: 'right', sortable: true },
  { name: 'url_id', label: 'URL', field: 'url_id', align: 'right', sortable: false },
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
    const data = await api.getDownloads({
      page, page_size: rowsPerPage,
      category: filterCategory.value || undefined,
      mode: filterMode.value || undefined,
      url_id: filterUrlId.value,
      sort_by: sortBy ?? 'id',
      sort_desc: descending,
    });
    rows.value = data.downloads;
    pagination.value = { page, rowsPerPage, rowsNumber: data.total, sortBy: sortBy ?? 'id', descending };
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  } finally { loading.value = false; }
}

function onRequest(props: { pagination: { page: number; rowsPerPage: number; sortBy: string | null; descending: boolean } }) {
  void load(props.pagination.page, props.pagination.rowsPerPage, props.pagination.sortBy, props.pagination.descending);
}

function onFilterChange() { void load(1, pagination.value.rowsPerPage, pagination.value.sortBy, pagination.value.descending); }

async function onRowClick(_: Event, row: DownloadRow) {
  selectedRow.value = row;
  detail.value = null;
  detailLoading.value = true;
  try {
    detail.value = await api.getDownload(row.id);
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  } finally {
    detailLoading.value = false;
  }
}

async function setHumanValid(row: DownloadRow, value: boolean | null) {
  try {
    await api.patchDownload(row.id, value);
    row.human_valid = value;
    // sync side panel if same row
    if (selectedRow.value?.id === row.id) selectedRow.value = { ...row };
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  }
}

onMounted(() => {
  void loadCategories();
  const uid = route.query.url_id;
  if (uid) filterUrlId.value = Number(uid);
  void load(1, 25, 'id', true);
});
</script>
