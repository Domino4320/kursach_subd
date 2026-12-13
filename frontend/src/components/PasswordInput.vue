<template>
  <div class="relative">
    <input
      :value="modelValue"
      @input="onInput"
      :type="showPassword ? 'text' : 'password'"
      :maxlength="maxlength"
      :placeholder="placeholder"
      :autocomplete="autocomplete"
      :inputmode="inputmode"
      class="input-field pr-10"
      :class="inputClass"
    />
    <button
      type="button"
      @click="showPassword = !showPassword"
      :title="showPassword ? 'Скрыть пароль' : 'Показать пароль'"
      :aria-label="showPassword ? 'Скрыть пароль' : 'Показать пароль'"
      tabindex="-1"
      class="absolute inset-y-0 right-0 px-3 flex items-center justify-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 transition-colors"
    >
      <EyeOff v-if="showPassword" class="w-4 h-4" />
      <Eye v-else class="w-4 h-4" />
    </button>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { Eye, EyeOff } from 'lucide-vue-next'

defineProps({
  modelValue: { type: String, default: '' },
  placeholder: { type: String, default: '••••••••' },
  maxlength: { type: [Number, String], default: 128 },
  inputClass: { type: String, default: '' },
  autocomplete: { type: String, default: undefined },
  inputmode: { type: String, default: undefined },
})

const emit = defineEmits(['update:modelValue', 'input'])
const showPassword = ref(false)

function onInput(event) {
  emit('update:modelValue', event.target.value)
  emit('input', event)
}
</script>
