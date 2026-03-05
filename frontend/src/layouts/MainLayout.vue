<template>
  <q-layout view="lHh Lpr lFf">
    <q-header elevated>
      <q-toolbar>
        <q-btn flat dense round icon="menu" aria-label="Menu" @click="toggleDrawer" />
        <q-toolbar-title>News Corpus</q-toolbar-title>
      </q-toolbar>
    </q-header>

    <q-drawer v-model="drawerOpen" show-if-above bordered>
      <q-list>
        <q-item-label header>Navigation</q-item-label>

        <q-item clickable v-ripple :to="{ path: '/' }" exact active-class="text-primary">
          <q-item-section avatar><q-icon name="dashboard" /></q-item-section>
          <q-item-section>Dashboard</q-item-section>
        </q-item>

        <q-item clickable v-ripple :to="{ path: '/urls' }" active-class="text-primary">
          <q-item-section avatar><q-icon name="link" /></q-item-section>
          <q-item-section>URLs</q-item-section>
        </q-item>

        <q-item clickable v-ripple :to="{ path: '/downloads' }" active-class="text-primary">
          <q-item-section avatar><q-icon name="download" /></q-item-section>
          <q-item-section>Downloads</q-item-section>
        </q-item>

        <q-item clickable v-ripple :to="{ path: '/articles' }" active-class="text-primary">
          <q-item-section avatar><q-icon name="article" /></q-item-section>
          <q-item-section>Parses</q-item-section>
        </q-item>

        <q-item clickable v-ripple :to="{ path: '/keywords' }" active-class="text-primary">
          <q-item-section avatar><q-icon name="label" /></q-item-section>
          <q-item-section>Keywords</q-item-section>
        </q-item>

        <q-item clickable v-ripple :to="{ path: '/vote' }" active-class="text-primary">
          <q-item-section avatar><q-icon name="how_to_vote" /></q-item-section>
          <q-item-section>Vote</q-item-section>
        </q-item>
      </q-list>
    </q-drawer>

    <q-page-container>
      <router-view />
    </q-page-container>
  </q-layout>
</template>

<script setup lang="ts">
import { ref } from 'vue';

const drawerOpen = ref(false);

function toggleDrawer() {
  drawerOpen.value = !drawerOpen.value;
}
</script>
