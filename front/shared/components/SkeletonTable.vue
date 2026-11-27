<script setup lang="ts">
/**
 * A table loading, drawn with the table's own markup: header and rows take the
 * loaded ones' heights (bars sit on the cells' line boxes), the last column holds
 * the row's action buttons.
 */
withDefaults(
  defineProps<{
    rows?: number;
    columns?: number;
    /** The first cell has a second, smaller line (a game's slug, a task's target). */
    twoLine?: boolean;
    /** The last column is the row's buttons (`btn-xs`). */
    actions?: boolean;
    /** `table-sm`. */
    small?: boolean;
    /** Only the table: the page's card is drawn around it. */
    bare?: boolean;
  }>(),
  { rows: 8, columns: 4, twoLine: false, actions: true, small: false, bare: false },
);

const WIDTHS = ["w-24", "w-36", "w-16", "w-28", "w-20", "w-32"];
</script>

<template>
  <div :class="bare ? 'overflow-hidden' : 'card bg-base-100 overflow-hidden'">
    <table class="table table-zebra" :class="{ 'table-sm': small }">
      <thead>
        <tr>
          <th v-for="column in columns" :key="column" :class="{ 'text-right': actions && column === columns }">
            <span class="skeleton inline-block align-middle h-3 w-14"></span>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row">
          <td v-for="column in columns" :key="column" :class="{ 'text-right': actions && column === columns }">
            <span v-if="actions && column === columns" class="skeleton inline-block align-middle h-6 w-14"></span>
            <template v-else-if="twoLine && column === 1">
              <span class="block"><span class="skeleton inline-block align-middle h-4 w-36 max-w-full"></span></span>
              <span class="block text-xs"><span class="skeleton inline-block align-middle h-3 w-24 max-w-full"></span></span>
            </template>
            <span
              v-else
              class="skeleton inline-block align-middle h-4 max-w-full"
              :class="WIDTHS[(row + column) % WIDTHS.length]"
            ></span>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
