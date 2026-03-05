<template>
  <q-page padding>
    <q-btn flat icon="arrow_back" label="Back" @click="$router.back()" class="q-mb-md" />

    <template v-if="article">
      <div class="text-h5 q-mb-xs">
        {{ (article.metadata as Record<string, unknown>)?.title ?? 'Article #' + article.id }}
      </div>
      <div class="text-caption text-grey q-mb-md">
        <a :href="article.url" target="_blank" class="text-primary">{{ article.url }}</a>
        &nbsp;·&nbsp;{{ article.category }}
        &nbsp;·&nbsp;{{ new Date(article.parsed_at * 1000).toLocaleDateString() }}
      </div>

      <q-card flat bordered class="q-mb-md">
        <q-card-section class="row items-center q-gutter-md">
          <div>
            <span class="text-subtitle2">Score: </span>
            <span
              :class="article.validity_score > 0 ? 'text-positive' : article.validity_score < 0 ? 'text-negative' : ''">
              {{ article.validity_score.toFixed(3) }}
            </span>
          </div>
          <div>
            <span class="text-subtitle2">Human: </span>
            <q-btn-group flat>
              <q-btn flat dense icon="thumb_up" :color="article.human_valid === true ? 'positive' : 'grey'"
                @click="setHumanValid(true)" />
              <q-btn flat dense icon="thumb_down" :color="article.human_valid === false ? 'negative' : 'grey'"
                @click="setHumanValid(false)" />
              <q-btn flat dense icon="remove" :color="article.human_valid === null ? 'grey-7' : 'grey'"
                @click="setHumanValid(null)" />
            </q-btn-group>
          </div>
        </q-card-section>

        <q-card-section v-if="article.validity_reason?.length">
          <div class="text-subtitle2 q-mb-xs">Validity reasons</div>
          <q-table :rows="article.validity_reason" :columns="reasonColumns" row-key="text" dense flat bordered
            hide-bottom />
        </q-card-section>
      </q-card>

      <q-card flat bordered>
        <q-card-section>
          <div class="text-subtitle2 q-mb-sm">Text</div>
          <div class="article-text" @mouseup="onTextMouseUp">{{ article.text ?? '(no text)' }}</div>
        </q-card-section>
      </q-card>
    </template>

    <q-spinner v-else-if="loading" size="3em" class="q-mt-xl block" />
    <div v-else class="text-negative">Not found.</div>

    <!-- Floating "Add as keyword" button -->
    <div v-if="selectionPopup.visible" class="selection-popup"
      :style="{ top: selectionPopup.y + 'px', left: selectionPopup.x + 'px' }">
      <q-btn size="sm" color="primary" icon="label" label="Add as keyword" @mousedown.prevent="openKeywordDialog" />
    </div>

    <!-- Keyword dialog -->
    <q-dialog v-model="kwDialog.open">
      <q-card style="min-width:320px">
        <q-card-section class="text-h6">Add keyword</q-card-section>
        <q-card-section class="q-pt-none q-gutter-sm">
          <q-input v-model="kwDialog.keyword" label="Keyword" dense outlined autofocus />
          <q-slider v-model.number="kwDialog.score" :min="-1" :max="1" :step="0.05" label label-always
            :color="kwDialog.score > 0 ? 'light-green' : 'red'" />
          <!-- <q-input v-model.number="kwDialog.score" label="Score" type="number" step="0.5" dense outlined /> -->
          <q-select v-model="kwDialog.category" :options="kwDialog.categoryOptions" option-label="label"
            option-value="value" emit-value map-options label="Category" dense outlined clearable />
        </q-card-section>
        <q-card-actions align="right">
          <q-btn flat label="Cancel" v-close-popup />
          <q-btn color="primary" label="Add" :loading="kwDialog.loading" @click="submitKeyword" />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </q-page>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted, onUnmounted } from 'vue';
import { useRoute } from 'vue-router';
import { useQuasar, type QTableProps } from 'quasar';
import * as api from '../api';
import type { ArticleDetail } from '../api';
import { useKeywordCounter } from '../useKeywordCounter';

const { increment: incrementKeywordCounter } = useKeywordCounter();

const $q = useQuasar();
const route = useRoute();
const article = ref<ArticleDetail | null>(null);
const loading = ref(true);

const reasonColumns: QTableProps['columns'] = [
  { name: 'kind', label: 'Kind', field: 'kind', align: 'left' },
  { name: 'score', label: 'Score', field: 'score', align: 'right' },
  { name: 'text', label: 'Reason', field: 'text', align: 'left' },
];

// ---------------------------------------------------------------------------
// Selection popup
// ---------------------------------------------------------------------------

const selectionPopup = reactive({ visible: false, x: 0, y: 0 });

function onTextMouseUp(e: MouseEvent) {
  const sel = window.getSelection();
  const text = sel?.toString().trim() ?? '';
  if (!text) {
    selectionPopup.visible = false;
    return;
  }
  // Position just above the mouse cursor
  const pageEl = (e.currentTarget as HTMLElement).closest('.q-page') as HTMLElement;
  const pageRect = pageEl?.getBoundingClientRect() ?? { left: 0, top: 0 };
  selectionPopup.x = e.clientX - pageRect.left;
  selectionPopup.y = e.clientY - pageRect.top - 40;
  selectionPopup.visible = true;
}

// Hide popup when clicking elsewhere
function onDocumentMouseDown(e: MouseEvent) {
  const popup = document.querySelector('.selection-popup');
  if (popup && !popup.contains(e.target as Node)) {
    selectionPopup.visible = false;
  }
}

// ---------------------------------------------------------------------------
// Keyword dialog
// ---------------------------------------------------------------------------

const kwDialog = reactive({
  open: false,
  keyword: '',
  score: 0.2,
  category: null as string | null,
  categoryOptions: [] as { label: string; value: string }[],
  loading: false,
});

function openKeywordDialog() {
  const text = window.getSelection()?.toString().trim() ?? '';
  if (!text) return;
  kwDialog.keyword = text;
  kwDialog.score = 0.2;
  kwDialog.category = article.value?.category ?? '';
  kwDialog.open = true;
  selectionPopup.visible = false;
}

async function submitKeyword() {
  if (!kwDialog.keyword.trim()) return;
  kwDialog.loading = true;
  try {
    await api.addKeyword(kwDialog.category || null, kwDialog.keyword.trim(), kwDialog.score);
    incrementKeywordCounter();
    $q.notify({ type: 'positive', message: `Keyword "${kwDialog.keyword}" added` });
    kwDialog.open = false;
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  } finally {
    kwDialog.loading = false;
  }
}

// ---------------------------------------------------------------------------
// Lifecycle
// ---------------------------------------------------------------------------

onMounted(async () => {
  document.addEventListener('mousedown', onDocumentMouseDown);
  try {
    article.value = await api.getArticle(Number(route.params.id));
    const cats = await api.getCategories();
    kwDialog.categoryOptions = [
      { label: 'Any category', value: '' },
      ...cats.map(c => ({ label: c, value: c })),
    ];
  } catch {
    article.value = null;
  } finally {
    loading.value = false;
  }
});
onUnmounted(() => document.removeEventListener('mousedown', onDocumentMouseDown));

async function setHumanValid(value: boolean | null) {
  if (!article.value) return;
  try {
    await api.patchArticle(article.value.id, value);
    article.value.human_valid = value;
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  }
}
</script>

<style scoped>
.article-text {
  white-space: pre-wrap;
  font-family: Georgia, serif;
  line-height: 1.7;
}

.selection-popup {
  position: absolute;
  z-index: 9999;
  pointer-events: auto;
}
</style>
