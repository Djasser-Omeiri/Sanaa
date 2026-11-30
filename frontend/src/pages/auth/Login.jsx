

import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Info, Mail } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { USE_MOCK_AUTH } from '../../api/auth.js'
import { DEMO_PASSWORD } from '../../api/mockAuth.js'
import { useAuth } from '../../auth/AuthContext.js'
import { validateLogin } from '../../auth/validation.js'
import { Button } from '../../components/ui.jsx'
import { AuthField, FormAlert, PasswordField } from './AuthFields.jsx'
import { AuthLayout } from './AuthLayout.jsx'

export default function Login() {
  const { t } = useTranslation()
  const { login } = useAuth()

  const [values, setValues] = useState({
    identifier: '',
    password: '',
  })
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const change = (event) =>
    setValues({
      ...values,
      [event.target.name]: event.target.value,
    })

  async function submit(event) {
    event.preventDefault()

    const found = validateLogin(values, t)
    setErrors(found)
    setFormError('')

    if (Object.keys(found).length) return

    setSubmitting(true)

    try {
      await login({
        identifier: values.identifier.trim(),
        password: values.password,
      })
    } catch (error) {
      setFormError(error.message)
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title={t('auth.loginTitle')}
      subtitle={t('auth.loginSubtitle')}
    >
      <form className="auth-form" onSubmit={submit} noValidate>
        <FormAlert>{formError}</FormAlert>

        <AuthField
          id="identifier"
          label={t('auth.emailOrPhone')}
          icon={Mail}
          placeholder={t('auth.emailPlaceholder')}
          autoComplete="username"
          value={values.identifier}
          onChange={change}
          error={errors.identifier}
        />

        <PasswordField
          id="password"
          label={t('auth.password')}
          placeholder={t('auth.passwordPlaceholder')}
          autoComplete="current-password"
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
            ? t('auth.loggingIn')
            : t('auth.loginButton')}
        </Button>

        <p className="auth-switch">
          {t('auth.noAccount')}{' '}
          <Link to="/register">
            {t('nav.register')}
          </Link>
        </p>

        {USE_MOCK_AUTH && (
          <p className="auth-demo">
            <Info size={16} aria-hidden="true" />
            <span>
              {t('auth.demoMode')}{' '}
              <b>client@sanaa.dz</b>,{' '}
              <b>worker@sanaa.dz</b> {t('auth.or')}{' '}
              <b>staff@sanaa.dz</b>{' '}
              {t('auth.withPassword')}{' '}
              <b>{DEMO_PASSWORD}</b>.
            </span>
          </p>
        )}
      </form>
    </AuthLayout>
  )
}
