<template>
  <q-page padding>
    <div class="text-h5 q-mb-md">Dashboard</div>

    <div class="row q-gutter-md q-mb-lg">
      <q-card flat bordered class="col-auto">
        <q-card-section>
          <div class="text-subtitle2 q-mb-xs">URLs</div>
          <div>Total: {{ stats?.urls.total ?? '…' }}</div>
          <div class="text-positive">Valid: {{ stats?.urls.positive ?? '…' }}</div>
          <div class="text-negative">Invalid: {{ stats?.urls.negative ?? '…' }}</div>
          <div>Human ✓: {{ stats?.urls.human_valid ?? '…' }}</div>
          <div>Human ✗: {{ stats?.urls.human_invalid ?? '…' }}</div>
        </q-card-section>
      </q-card>

      <q-card flat bordered class="col-auto">
        <q-card-section>
          <div class="text-subtitle2 q-mb-xs">Downloads</div>
          <div>Total: {{ stats?.downloads.total ?? '…' }}</div>
          <div>URLs fetched: {{ stats?.downloads.urls_fetched ?? '…' }}</div>
          <div class="text-positive">URLs fetched OK: {{ stats?.downloads.urls_fetched_ok ?? '…' }}</div>
          <div class="text-positive">Valid: {{ stats?.downloads.positive ?? '…' }}</div>
          <div class="text-negative">Invalid: {{ stats?.downloads.negative ?? '…' }}</div>
          <div>Human ✓: {{ stats?.downloads.human_valid ?? '…' }}</div>
          <div>Human ✗: {{ stats?.downloads.human_invalid ?? '…' }}</div>
        </q-card-section>
      </q-card>

      <q-card flat bordered class="col-auto">
        <q-card-section>
          <div class="text-subtitle2 q-mb-xs">Parses</div>
          <div>Total: {{ stats?.parses.total ?? '…' }}</div>
          <div class="text-positive">URLs parsed OK: {{ stats?.parses.urls_parsed_ok ?? '…' }}</div>
          <div class="text-positive">Valid: {{ stats?.parses.positive ?? '…' }}</div>
          <div class="text-negative">Invalid: {{ stats?.parses.negative ?? '…' }}</div>
          <div>Human ✓: {{ stats?.parses.human_valid ?? '…' }}</div>
          <div>Human ✗: {{ stats?.parses.human_invalid ?? '…' }}</div>
        </q-card-section>
      </q-card>
    </div>

    <div class="text-h6 q-mb-sm">Pipeline</div>
    <div class="row q-gutter-md q-mb-lg">
      <q-card flat bordered class="col-auto">
        <q-card-section>
          <div class="text-subtitle2 q-mb-sm">Download</div>
          <q-select v-model="dlMode" :options="['direct', 'socks']" label="Mode" dense outlined class="q-mb-sm"
            style="min-width:160px" />
          <q-input v-model.number="dlMaxScore" type="number" step="0.1" label="Max score" dense outlined
            class="q-mb-sm" />
          <q-btn label="Run Download" color="primary" :loading="dlLoading" @click="runDownload" />
        </q-card-section>
      </q-card>

      <q-card flat bordered class="col-auto">
        <q-card-section>
          <div class="text-subtitle2 q-mb-sm">Parse</div>
          <q-select v-model="parseMode" :options="['trafilatura', 'justext', 'readability']" label="Mode" dense outlined
            class="q-mb-sm" style="min-width:160px" />
          <q-input v-model.number="parseMaxScore" type="number" step="0.1" label="Max score" dense outlined
            class="q-mb-sm" />
          <q-btn label="Run Parse" color="primary" :loading="parseLoading" @click="runParse" />
        </q-card-section>
      </q-card>
    </div>

    <div class="text-h6 q-mb-sm">Jobs</div>
    <q-table :rows="jobsList" :columns="jobColumns" row-key="id" :loading="jobsLoading" dense flat bordered hide-bottom>
      <template #body-cell-status="props">
        <q-td :props="props">
          <q-badge :color="statusColor(props.row.status as string)">{{ props.row.status }}</q-badge>
        </q-td>
      </template>
      <template #body-cell-progress="props">
        <q-td :props="props">{{ props.row.progress }} / {{ props.row.total }}</q-td>
      </template>
    </q-table>
  </q-page>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue';
import { useQuasar } from 'quasar';
import * as api from '../api';
import type { Stats, Job } from '../api';

const $q = useQuasar();
const stats = ref<Stats | null>(null);
const jobsList = ref<Job[]>([]);
const jobsLoading = ref(false);
const dlMode = ref('direct');
const dlMaxScore = ref(0.0);
const dlLoading = ref(false);
const parseMode = ref('trafilatura');
const parseMaxScore = ref(0.0);
const parseLoading = ref(false);

const jobColumns = [
  { name: 'kind', label: 'Kind', field: 'kind', align: 'left' as const },
  { name: 'mode', label: 'Mode', field: 'mode', align: 'left' as const },
  { name: 'max_score', label: 'Max score', field: 'max_score', align: 'right' as const },
  { name: 'status', label: 'Status', field: 'status', align: 'left' as const },
  { name: 'progress', label: 'Progress', field: 'progress', align: 'right' as const },
  { name: 'error', label: 'Error', field: 'error', align: 'left' as const },
];

function statusColor(s: string) {
  return s === 'done' ? 'positive' : s === 'error' ? 'negative' : 'warning';
}

async function loadStats() {
  try { stats.value = await api.getStats(); } catch { /* ignore */ }
}

async function loadJobs() {
  jobsLoading.value = true;
  try { jobsList.value = await api.getJobs(); } finally { jobsLoading.value = false; }
}

async function runDownload() {
  dlLoading.value = true;
  try {
    jobsList.value.unshift(await api.startDownload(dlMode.value, dlMaxScore.value));
    $q.notify({ type: 'positive', message: 'Download job started' });
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  } finally { dlLoading.value = false; }
}

async function runParse() {
  parseLoading.value = true;
  try {
    jobsList.value.unshift(await api.startParse(parseMode.value, parseMaxScore.value));
    $q.notify({ type: 'positive', message: 'Parse job started' });
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  } finally { parseLoading.value = false; }
}

let poll: ReturnType<typeof setInterval> | null = null;
onMounted(() => {
  void loadStats(); void loadJobs();
  poll = setInterval(() => { void loadStats(); void loadJobs(); }, 3000);
});
onUnmounted(() => { if (poll) clearInterval(poll); });
</script>
