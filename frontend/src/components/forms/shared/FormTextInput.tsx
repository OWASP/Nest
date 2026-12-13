'use client'

import { Input } from '@heroui/react'

const COMMON_INPUT_CLASS_NAMES = {
  base: 'w-full min-w-0',
  label: 'text-sm font-semibold text-gray-600 dark:text-gray-300',
  input: 'text-gray-800 dark:text-gray-200',
  inputWrapper: 'bg-gray-50 dark:bg-gray-800',
  helperWrapper: 'min-w-0 max-w-full w-full',
  errorMessage: 'break-words whitespace-normal max-w-full w-full',
}

interface FormTextInputProps {
  id: string
  type?: string
  label: string
  placeholder?: string
  value: string
  onValueChange: (value: string) => void
  error?: string
  touched?: boolean
  required?: boolean
  min?: number | string
  className?: string
  onBlur?: () => void
  maxLength?: number
  showCharCount?: boolean
  disabled?: boolean
}

export const FormTextInput = ({
  id,
  type = 'text',
  label,
  placeholder,
  value,
  onValueChange,
  error,
  touched,
  required = false,
  min,
  className,
  onBlur,
  maxLength,
  showCharCount = false,
  disabled = false,
}: FormTextInputProps) => {
  const charCount = value.length
  const isNearLimit = maxLength !== undefined && charCount >= maxLength - 10
  const isAtLimit = maxLength !== undefined && charCount >= maxLength
  let counterColorClass = 'text-gray-400 dark:text-gray-500'
  if (isAtLimit) counterColorClass = 'text-red-500'
  else if (isNearLimit) counterColorClass = 'text-amber-500'
  const showCounter = showCharCount && maxLength !== undefined
  const counterId = `${id}-char-count`
  return (
    <div className={className || 'w-full min-w-0'} style={{ maxWidth: '100%', overflow: 'hidden' }}>
      <Input
        id={id}
        type={type}
        label={label}
        labelPlacement="outside"
        placeholder={placeholder}
        value={value}
        onValueChange={onValueChange}
        onBlur={onBlur}
        isRequired={required}
        isDisabled={disabled}
        isInvalid={touched && !!error}
        errorMessage={touched ? error : undefined}
        min={min}
        maxLength={maxLength}
        aria-describedby={showCounter ? counterId : undefined}
        classNames={COMMON_INPUT_CLASS_NAMES}
      />
      {showCounter && (
        <p
          id={counterId}
          className={`mt-1 text-right text-xs font-medium transition-colors ${counterColorClass}`}
        >
          {charCount}/{maxLength} characters
          {isAtLimit && <span className="ml-1 font-semibold">- limit reached</span>}
        </p>
      )}
    </div>
  )
}
