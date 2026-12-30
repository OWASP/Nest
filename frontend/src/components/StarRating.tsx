'use client'

import { Button } from '@heroui/button'
import { type KeyboardEvent, useRef, useState } from 'react'
import { FaStar } from 'react-icons/fa6'
import { IconWrapper } from 'wrappers/IconWrapper'

export const MAX_RATING = 5

const STARS = Array.from({ length: MAX_RATING }, (_, index) => index + 1)

const SIZE_CLASSES = {
  sm: 'h-3.5 w-3.5',
  md: 'h-5 w-5',
  lg: 'h-7 w-7',
} as const

const starColor = (isFilled: boolean) =>
  isFilled ? 'text-yellow-500' : 'text-gray-300 dark:text-gray-600'

type StarRatingProps = {
  value: number
  onChange?: (rating: number) => void
  isDisabled?: boolean
  label?: string
  size?: keyof typeof SIZE_CLASSES
}

const StarRating = ({
  value,
  onChange,
  isDisabled = false,
  label = 'Rating',
  size = 'md',
}: StarRatingProps) => {
  const [previewed, setPreviewed] = useState(0)
  const starButtons = useRef<(HTMLButtonElement | null)[]>([])
  const sizeClass = SIZE_CLASSES[size]

  if (!onChange) {
    return (
      <span
        className="flex items-center gap-0.5"
        role="img"
        aria-label={`${label}: ${value} out of ${MAX_RATING} stars`}
      >
        {STARS.map((star) => (
          <IconWrapper
            key={star}
            aria-hidden="true"
            className={`${sizeClass} ${starColor(star <= Math.round(value))}`}
            icon={FaStar}
          />
        ))}
      </span>
    )
  }

  const displayed = previewed || value
  const tabStop = STARS.includes(value) ? value : 1

  const handleKeyDown = (event: KeyboardEvent, index: number) => {
    if (isDisabled) return

    let direction: number
    switch (event.key) {
      case 'ArrowRight':
      case 'ArrowDown':
        direction = 1
        break
      case 'ArrowLeft':
      case 'ArrowUp':
        direction = -1
        break
      default:
        return
    }

    event.preventDefault()
    const nextIndex = (index + direction + MAX_RATING) % MAX_RATING
    starButtons.current[nextIndex]?.focus()
    onChange(STARS[nextIndex])
  }

  return (
    <fieldset
      className="flex items-center gap-1 border-none p-0"
      aria-label={label}
      role="radiogroup"
    >
      <legend className="sr-only">{label}</legend>
      {STARS.map((star, index) => (
        <span
          key={star}
          onMouseEnter={() => !isDisabled && setPreviewed(star)}
          onMouseLeave={() => setPreviewed(0)}
          onFocus={() => !isDisabled && setPreviewed(star)}
          onBlur={() => setPreviewed(0)}
        >
          <Button
            aria-checked={star === value}
            aria-label={`${star} ${star === 1 ? 'star' : 'stars'}`}
            className="h-auto min-w-0 bg-transparent p-0.5 transition-transform hover:scale-110"
            disableAnimation
            isDisabled={isDisabled}
            isIconOnly
            onKeyDown={(event) => handleKeyDown(event, index)}
            onPress={() => onChange(star)}
            ref={(button: HTMLButtonElement | null) => {
              starButtons.current[index] = button
            }}
            role="radio"
            tabIndex={!isDisabled && star === tabStop ? 0 : -1}
            type="button"
          >
            <IconWrapper
              aria-hidden="true"
              className={`${sizeClass} ${starColor(star <= displayed)}`}
              icon={FaStar}
            />
          </Button>
        </span>
      ))}
    </fieldset>
  )
}

export default StarRating
