import { ref } from 'vue';

const keywordsSinceRerank = ref(0);

export function useKeywordCounter() {
  function increment() {
    keywordsSinceRerank.value++;
  }

  function reset() {
    keywordsSinceRerank.value = 0;
  }

  return { keywordsSinceRerank, increment, reset };
}
