import { renderHook } from '@testing-library/react'
import { useFormValidation, type ValidationRule } from 'components/forms/shared/useFormValidation'

describe('useFormValidation', () => {
  it('executes validators and populates error keys only when shouldValidate is true', () => {
    const activeValidator = jest.fn(() => 'Name is required')
    const inactiveValidator = jest.fn(() => 'Description is required')

    const rules: ValidationRule[] = [
      { field: 'name', shouldValidate: true, validator: activeValidator },
      { field: 'description', shouldValidate: false, validator: inactiveValidator },
    ]

    const { result } = renderHook(() => useFormValidation(rules, ['initial']))

    expect(activeValidator).toHaveBeenCalledTimes(1)
    expect(inactiveValidator).not.toHaveBeenCalled()
    expect(result.current).toEqual({ name: 'Name is required' })
    expect('description' in result.current).toBe(false)
  })

  it('stores undefined for validated fields whose validator passes', () => {
    const passingValidator = jest.fn(() => undefined)
    const failingValidator = jest.fn(() => 'Invalid value')

    const rules: ValidationRule[] = [
      { field: 'name', shouldValidate: true, validator: passingValidator },
      { field: 'dates', shouldValidate: true, validator: failingValidator },
    ]

    const { result } = renderHook(() => useFormValidation(rules, ['a', 'b']))

    expect(passingValidator).toHaveBeenCalledTimes(1)
    expect(failingValidator).toHaveBeenCalledTimes(1)
    expect('name' in result.current).toBe(true)
    expect(result.current.name).toBeUndefined()
    expect(result.current.dates).toBe('Invalid value')
  })

  it('returns an empty object when validation rules are empty', () => {
    const { result } = renderHook(() => useFormValidation([], []))

    expect(result.current).toEqual({})
  })

  it('keeps existing field error when a later rule for the same field is disabled', () => {
    const firstValidator = jest.fn(() => 'First error')
    const secondValidator = jest.fn(() => 'Second error')

    const rules: ValidationRule[] = [
      { field: 'name', shouldValidate: true, validator: firstValidator },
      { field: 'name', shouldValidate: false, validator: secondValidator },
    ]

    const { result } = renderHook(() => useFormValidation(rules, ['x']))

    expect(firstValidator).toHaveBeenCalledTimes(1)
    expect(secondValidator).not.toHaveBeenCalled()
    expect(result.current).toEqual({ name: 'First error' })
  })

  it('memoizes result when dependencies are unchanged and recomputes when dependencies change', () => {
    let currentValue = ''
    const validator = jest.fn(() => (currentValue ? undefined : 'Required'))

    const { result, rerender } = renderHook(
      ({ dep, shouldValidate }) =>
        useFormValidation([{ field: 'name', shouldValidate, validator }], [dep]),
      { initialProps: { dep: '', shouldValidate: true } }
    )

    const initialErrors = result.current
    expect(initialErrors).toEqual({ name: 'Required' })
    expect(validator).toHaveBeenCalledTimes(1)

    // Rerender with same dependency value; validator should not re-run even with new rules array.
    rerender({ dep: '', shouldValidate: false })
    expect(result.current).toBe(initialErrors)
    expect(validator).toHaveBeenCalledTimes(1)

    // Change dependency value; hook should recompute.
    currentValue = 'OWASP Nest'
    rerender({ dep: 'OWASP Nest', shouldValidate: true })
    expect(result.current).not.toBe(initialErrors)
    expect(result.current).toEqual({ name: undefined })
    expect(validator).toHaveBeenCalledTimes(2)
  })
})
