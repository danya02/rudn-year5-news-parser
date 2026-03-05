import type { RouteRecordRaw } from 'vue-router';

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    component: () => import('layouts/MainLayout.vue'),
    children: [
      { path: '', component: () => import('pages/IndexPage.vue') },
      { path: 'urls', component: () => import('pages/UrlsPage.vue') },
      { path: 'articles', component: () => import('pages/ArticlesPage.vue') },
      { path: 'articles/:id', component: () => import('pages/ArticleDetailPage.vue') },
      { path: 'downloads', component: () => import('pages/DownloadsPage.vue') },
      { path: 'keywords', component: () => import('pages/KeywordsPage.vue') },
      { path: 'vote', component: () => import('pages/VotePage.vue') },
    ],
  },

  // Always leave this as last one,
  // but you can also remove it
  {
    path: '/:catchAll(.*)*',
    component: () => import('pages/ErrorNotFound.vue'),
  },
];

export default routes;
