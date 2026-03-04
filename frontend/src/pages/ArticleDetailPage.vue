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
            <span :class="article.validity_score > 0 ? 'text-positive' : article.validity_score < 0 ? 'text-negative' : ''">
              {{ article.validity_score.toFixed(3) }}
            </span>
          </div>
          <div>
            <span class="text-subtitle2">Human: </span>
            <q-btn-group flat>
              <q-btn flat dense icon="thumb_up" :color="article.human_valid === true ? 'positive' : 'grey'" @click="setHumanValid(true)" />
              <q-btn flat dense icon="thumb_down" :color="article.human_valid === false ? 'negative' : 'grey'" @click="setHumanValid(false)" />
              <q-btn flat dense icon="remove" :color="article.human_valid === null ? 'grey-7' : 'grey'" @click="setHumanValid(null)" />
            </q-btn-group>
          </div>
        </q-card-section>

        <q-card-section v-if="article.validity_reason?.length">
          <div class="text-subtitle2 q-mb-xs">Validity reasons</div>
          <q-table :rows="article.validity_reason" :columns="reasonColumns" row-key="text" dense flat bordered hide-bottom />
        </q-card-section>
      </q-card>

      <q-card flat bordered>
        <q-card-section>
          <div class="text-subtitle2 q-mb-sm">Text</div>
          <div class="article-text">{{ article.text ?? '(no text)' }}</div>
        </q-card-section>
      </q-card>
    </template>

    <q-spinner v-else-if="loading" size="3em" class="q-mt-xl block" />
    <div v-else class="text-negative">Not found.</div>
  </q-page>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue';
import { useRoute } from 'vue-router';
import { useQuasar, type QTableProps } from 'quasar';
import * as api from '../api';
import type { ArticleDetail } from '../api';

const $q = useQuasar();
const route = useRoute();
const article = ref<ArticleDetail | null>(null);
const loading = ref(true);

const reasonColumns: QTableProps['columns'] = [
  { name: 'kind', label: 'Kind', field: 'kind', align: 'left' },
  { name: 'score', label: 'Score', field: 'score', align: 'right' },
  { name: 'text', label: 'Reason', field: 'text', align: 'left' },
];

onMounted(async () => {
  try {
    article.value = await api.getArticle(Number(route.params.id));
  } catch {
    article.value = null;
  } finally {
    loading.value = false;
  }
});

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
</style>
