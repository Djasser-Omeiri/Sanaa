
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { HardHat, Mail, User } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../../auth/AuthContext.js'
import { validateRegister } from '../../auth/validation.js'
import { Button } from '../../components/ui.jsx'
import { AuthField, FormAlert, PasswordField } from './AuthFields.jsx'
import { AuthLayout } from './AuthLayout.jsx'

// Staff accounts are created in Django admin, so only these two roles can sign up (A1.1).
const ROLES = [
  ['client', User, 'register.client', 'register.clientHint'],
  ['worker', HardHat, 'register.worker', 'register.workerHint'],
]

// Maps backend field names to the form fields.
const FIELD_NAMES = {
  full_name: 'fullName',
  email: 'identifier',
  phone: 'identifier',
  password: 'password',
  role: 'role',
}

export default function Register() {
  const { t } = useTranslation()
  const { register } = useAuth()

  const [values, setValues] = useState({
    role: 'client',
    fullName: '',
    identifier: '',
    password: '',
  })
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const change = (event) =>
    setValues({ ...values, [event.target.name]: event.target.value })

  async function submit(event) {
    event.preventDefault()

    const found = validateRegister(values, t)
    setErrors(found)
    setFormError('')

    if (Object.keys(found).length) return

    setSubmitting(true)

    try {
      await register({
        ...values,
        fullName: values.fullName.trim(),
        identifier: values.identifier.trim(),
      })
    } catch (error) {
      const fieldErrors = Object.fromEntries(
        Object.entries(error.fields ?? {})
          .filter(([name]) => FIELD_NAMES[name])
          .map(([name, message]) => [FIELD_NAMES[name], message])
      )

      setErrors(fieldErrors)
      setFormError(error.message)
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title={t('register.title')}
      subtitle={t('register.subtitle')}
    >
      <form className="auth-form" onSubmit={submit} noValidate>
        <FormAlert>{formError}</FormAlert>

        <fieldset className="role-choice">
          <legend>{t('register.joinAs')}</legend>

          {ROLES.map(([value, Icon, label, hint]) => (
            <label
              key={value}
              className={values.role === value ? 'selected' : ''}
            >
              <input
                type="radio"
                name="role"
                value={value}
                checked={values.role === value}
                onChange={change}
              />

              <Icon size={22} aria-hidden="true" />

              <span>
                <b>{t(label)}</b>
                <small>{t(hint)}</small>
              </span>
            </label>
          ))}
        </fieldset>

        <AuthField
          id="fullName"
          label={t('register.fullName')}
          icon={User}
          placeholder={t('register.fullNamePlaceholder')}
          autoComplete="name"
          value={values.fullName}
          onChange={change}
          error={errors.fullName}
        />

        <AuthField
          id="identifier"
          label={t('register.emailOrPhone')}
          icon={Mail}
          placeholder={t('register.emailPlaceholder')}
          autoComplete="username"
          value={values.identifier}
          onChange={change}
          error={errors.identifier}
        />

        <PasswordField
          id="password"
          label={t('auth.password')}
          placeholder={t('register.passwordPlaceholder')}
          autoComplete="new-password"
          value={values.password}
          onChange={change}
          error={errors.password}
        />

        <Button
          type="submit"
          className="btn-block auth-submit"
          disabled={submitting}
        >
          {submitting
            ? t('register.creating')
            : t('register.createAccount')}
        </Button>

        <p className="auth-switch">
          {t('register.haveAccount')}{' '}
          <Link to="/login">{t('nav.login')}</Link>
        </p>
      </form>
    </AuthLayout>
  )
}
