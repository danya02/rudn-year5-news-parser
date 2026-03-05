<template>
  <q-page padding>
    <div class="row items-center q-mb-md">
      <div class="text-h5 col">Keywords</div>
      <q-btn :color="dirty ? 'warning' : 'primary'" icon="refresh" label="Rerank everything" :loading="rerankLoading"
        @click="rerank" />
    </div>

    <q-card flat bordered class="q-mb-md">
      <q-card-section>
        <div class="text-subtitle2 q-mb-sm">Add keyword</div>
        <div class="row q-gutter-sm items-end">
          <q-input v-model="newCategory" label="Category (empty for all)" dense outlined class="col-2" />
          <q-input v-model="newKeyword" label="Keyword" dense outlined class="col-3" />
          <q-input v-model.number="newScore" label="Score" type="number" step="0.1" dense outlined class="col-1" />
          <q-btn label="Add" color="primary" :loading="addLoading" @click="addKeyword" />
        </div>
      </q-card-section>
    </q-card>

    <div class="row q-gutter-sm q-mb-md">
      <q-select v-model="filterCategory" :options="['', ...allCategories]" label="Filter by category" dense outlined
        clearable style="min-width:200px" @update:model-value="onFilterChange" />
    </div>

    <q-table :rows="rows" :columns="columns" row-key="id" :loading="loading" dense flat bordered>
      <template #body-cell-score="props">
        <q-td :props="props">
          <span :class="props.row.score > 0 ? 'text-positive' : props.row.score < 0 ? 'text-negative' : ''">
            {{ (props.row.score as number).toFixed(2) }}
          </span>
          <q-popup-edit v-model="props.row.score" buttons @save="(v, old) => onSaveScore(props.row, v, old)">
            <template #default="scope">
              <q-input v-model.number="scope.value" type="number" step="0.1" dense autofocus @keyup.enter="scope.set" />
            </template>
          </q-popup-edit>
        </q-td>
      </template>
      <template #body-cell-actions="props">
        <q-td :props="props">
          <q-btn flat dense icon="delete" color="negative" @click="confirmDelete(props.row)" />
        </q-td>
      </template>
    </q-table>
  </q-page>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue';
import { useQuasar, type QTableProps } from 'quasar';
import * as api from '../api';
import type { Keyword } from '../api';
import { useKeywordCounter } from '../useKeywordCounter';

const { increment: incrementKeywordCounter, reset: resetKeywordCounter } = useKeywordCounter();

const $q = useQuasar();
const rows = ref<Keyword[]>([]);
const allCategories = ref<string[]>([]);
const loading = ref(false);
const addLoading = ref(false);
const dirty = ref(false);
const rerankLoading = ref(false);
const newCategory = ref('');
const newKeyword = ref('');
const newScore = ref(0.1);
const filterCategory = ref('');

const columns: QTableProps['columns'] = [
  { name: 'id', label: 'ID', field: 'id', align: 'right', sortable: true },
  { name: 'category', label: 'Category', field: 'category', align: 'left', sortable: true },
  { name: 'keyword', label: 'Keyword', field: 'keyword', align: 'left', sortable: true },
  { name: 'score', label: 'Score (click to edit)', field: 'score', align: 'right', sortable: true },
  { name: 'actions', label: '', field: 'id', align: 'center', sortable: false },
];

async function load() {
  loading.value = true;
  try {
    rows.value = await api.getKeywords(filterCategory.value || undefined);
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  } finally { loading.value = false; }
}

function onFilterChange() { void load(); }

async function rerank() {
  rerankLoading.value = true;
  try {
    await api.startRerank();
    dirty.value = false;
    resetKeywordCounter();
    $q.notify({ type: 'positive', message: 'Rerank job started' });
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  } finally { rerankLoading.value = false; }
}

async function addKeyword() {
  if (!newKeyword.value.trim()) {
    $q.notify({ type: 'warning', message: 'Category and keyword are required' });
    return;
  }
  addLoading.value = true;
  try {
    const kw = await api.addKeyword(newCategory.value.trim() === '' ? null : newCategory.value.trim(), newKeyword.value.trim(), newScore.value);
    rows.value.push(kw);
    if (!allCategories.value.includes(kw.category)) allCategories.value.push(kw.category);
    newKeyword.value = '';
    dirty.value = true;
    incrementKeywordCounter();
    $q.notify({ type: 'positive', message: 'Keyword added' });
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  } finally { addLoading.value = false; }
}

async function onSaveScore(row: Keyword, val: unknown, old: unknown) {
  const score = Number(val);
  if (isNaN(score)) return;
  try {
    await api.patchKeyword(row.id, score);
    row.score = score;
    dirty.value = true;
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
    row.score = Number(old);
  }
}

function confirmDelete(row: Keyword) {
  $q.dialog({
    title: 'Delete keyword',
    message: `Delete "${row.keyword}" from "${row.category}"?`,
    cancel: true,
  }).onOk(() => {
    void (async () => {
      try {
        await api.deleteKeyword(row.id);
        rows.value = rows.value.filter(r => r.id !== row.id);
        dirty.value = true;
      } catch (e) {
        $q.notify({ type: 'negative', message: String(e) });
      }
    })();
  });
}

onMounted(() => {
  api.getCategories().then(c => { allCategories.value = c; }).catch(() => { });
  void load();
});
</script>
