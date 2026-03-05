<template>
  <q-page class="vote-page">
    <!-- Loading / empty states -->
    <div v-if="loading" class="vote-overlay">
      <q-spinner size="4em" color="primary" />
    </div>
    <div v-else-if="!article" class="vote-overlay">
      <q-icon name="check_circle" size="4em" color="positive" />
      <div class="text-h6 q-mt-md">All articles have been voted on!</div>
    </div>

    <!-- Main voting layout -->
    <template v-else>
      <!-- Reject button (left) -->
      <button class="vote-btn vote-btn--reject" :class="{ 'vote-btn--flash': flashReject }" @click="vote(false)"
        title="Reject (←)">
        <q-icon name="thumb_down" size="3em" />
      </button>

      <!-- Article content -->
      <div class="vote-content">
        <div class="vote-meta text-caption text-grey q-mb-sm">
          <a :href="article.url" target="_blank" class="text-primary">{{ article.url }}</a>
          &nbsp;·&nbsp;{{ article.category }}
          &nbsp;·&nbsp;score: <span :class="article.validity_score > 0 ? 'text-positive' : 'text-negative'">{{
            article.validity_score.toFixed(2) }}</span>
          <q-badge v-if="isAttentionCheck" color="warning" label="attention check" class="q-ml-sm" />
        </div>

        <div class="text-h6 q-mb-md">
          {{ (article.metadata as Record<string, unknown>)?.title ?? 'Article #' + article.id }}
        </div>

        <div class="vote-text">{{ article.text ?? '(no text)' }}</div>
      </div>

      <!-- Accept button (right) -->
      <button class="vote-btn vote-btn--accept" :class="{ 'vote-btn--flash': flashAccept }" @click="vote(true)"
        title="Accept (→)">
        <q-icon name="thumb_up" size="3em" />
      </button>
    </template>
  </q-page>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue';
import { useQuasar } from 'quasar';
import * as api from '../api';
import type { ArticleDetail } from '../api';

const $q = useQuasar();

const article = ref<ArticleDetail | null>(null);
const loading = ref(true);
const flashAccept = ref(false);
const flashReject = ref(false);
const isAttentionCheck = ref(false);

async function loadNext() {
  loading.value = true;
  article.value = null;
  try {
    const next = await api.getRandomArticle();
    isAttentionCheck.value = next.human_valid !== null;
    article.value = next;
  } catch {
    article.value = null;
  } finally {
    loading.value = false;
  }
}

function confirm(message: string, okColor: string): Promise<boolean> {
  return new Promise((resolve) => {
    $q.dialog({
      title: 'Are you sure?',
      message,
      html: true,
      ok: { label: 'Yes, proceed', color: okColor },
      cancel: { label: 'Cancel', flat: true },
    }).onOk(() => resolve(true)).onCancel(() => resolve(false));
  });
}

async function vote(valid: boolean) {
  if (!article.value || loading.value) return;
  const art = article.value;

  // Attention check: vote disagrees with previously stored human vote
  if (isAttentionCheck.value && art.human_valid !== valid) {
    const expected = art.human_valid;
    const ok = await confirm(
      `This article was previously marked as <b>${expected ? 'accepted' : 'rejected'}</b>. You are voting to <b>${valid ? 'accept' : 'reject'}</b> it. Do you want to change the vote?`,
      valid ? 'positive' : 'negative',
    );
    if (!ok) return;
  }

  // High-confidence score check: vote disagrees with the computed score signal
  const score = art.validity_score;
  if (score > 1 && !valid) {
    const ok = await confirm(
      `The computed score for this article is <b>+${score.toFixed(2)}</b> (strongly positive), but you are voting to <b>reject</b> it. Are you sure?`,
      'negative',
    );
    if (!ok) return;
  } else if (score < -1 && valid) {
    const ok = await confirm(
      `The computed score for this article is <b>${score.toFixed(2)}</b> (strongly negative), but you are voting to <b>accept</b> it. Are you sure?`,
      'positive',
    );
    if (!ok) return;
  }

  if (valid) {
    flashAccept.value = true;
    setTimeout(() => (flashAccept.value = false), 300);
  } else {
    flashReject.value = true;
    setTimeout(() => (flashReject.value = false), 300);
  }

  if (isAttentionCheck.value) {
    const correct = article.value.human_valid === valid;
    $q.notify({
      type: correct ? 'positive' : 'warning',
      message: correct ? 'Attention check passed!' : 'Vote changed.',
      timeout: 1500,
    });
  }

  const id = article.value.id;
  // Optimistically move to next, submit in background
  await loadNext();
  try {
    await api.patchArticle(id, valid);
  } catch (e) {
    $q.notify({ type: 'negative', message: String(e) });
  }
}

function onKeyDown(e: KeyboardEvent) {
  if (e.key === 'ArrowLeft') void vote(false);
  else if (e.key === 'ArrowRight') void vote(true);
}

onMounted(() => {
  document.addEventListener('keydown', onKeyDown);
  void loadNext();
});
onUnmounted(() => document.removeEventListener('keydown', onKeyDown));
</script>

<style scoped>
.vote-page {
  display: flex;
  flex-direction: row;
  align-items: stretch;
  min-height: 100vh;
}

.vote-overlay {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
}

.vote-btn {
  flex: 0 0 100px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  cursor: pointer;
  transition: background 0.15s, opacity 0.15s;
  font-size: 1rem;
  outline: none;
}

.vote-btn--reject {
  background: rgba(244, 67, 54, 0.08);
  color: #f44336;
}

.vote-btn--reject:hover {
  background: rgba(244, 67, 54, 0.2);
}

.vote-btn--accept {
  background: rgba(76, 175, 80, 0.08);
  color: #4caf50;
}

.vote-btn--accept:hover {
  background: rgba(76, 175, 80, 0.2);
}

.vote-btn--flash {
  opacity: 0.4;
}

.vote-content {
  flex: 1;
  padding: 24px;
  overflow-y: auto;
  max-height: 100vh;
}

.vote-text {
  white-space: pre-wrap;
  font-family: Georgia, serif;
  line-height: 1.7;
  font-size: 1rem;
}

.vote-meta {
  word-break: break-all;
}
</style>
