<script setup lang="ts">
import {onMounted,onBeforeUnmount,ref} from 'vue'
import {mount,type SiluEditor,type EditorOptions} from '@silhouette-fridays/silu/editor'
const props=defineProps<{options:EditorOptions}>()
const host=ref<HTMLElement>()
let editor:SiluEditor|undefined
onMounted(()=>{editor=mount(host.value!,props.options)})
onBeforeUnmount(()=>editor?.remove())
</script>
<template><div ref="host" style="height:80vh"></div></template>
