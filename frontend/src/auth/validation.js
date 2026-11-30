
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const PHONE = /^\+?\d{9,13}$/

export const isEmailOrPhone = (value) =>
  EMAIL.test(value.trim()) ||
  PHONE.test(value.replace(/[\s-]/g, ''))

export function validateLogin({ identifier, password }, t) {
  const errors = {}

  if (!identifier.trim()) {
    errors.identifier = t('validation.identifierRequired')
  } else if (!isEmailOrPhone(identifier)) {
    errors.identifier = t('validation.identifierInvalid')
  }

  if (!password) {
    errors.password = t('validation.passwordRequired')
  }

  return errors
}

// Mirrors Django's default password validators.
export function validateRegister(
  { fullName, identifier, password, role },
  t
) {
  const errors = {}

  if (fullName.trim().length < 2) {
    errors.fullName = t('validation.fullNameRequired')
  }

  if (!identifier.trim()) {
    errors.identifier = t('validation.identifierRequired')
  } else if (!isEmailOrPhone(identifier)) {
    errors.identifier = t('validation.identifierInvalid')
  }

  if (password.length < 8) {
    errors.password = t('validation.passwordMinLength')
  } else if (/^\d+$/.test(password)) {
    errors.password = t('validation.passwordOnlyNumbers')
  }

  if (!['client', 'worker'].includes(role)) {
    errors.role = t('validation.roleRequired')
  }

  return errors
}
