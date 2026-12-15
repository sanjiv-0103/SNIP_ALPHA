
import ApiForm from '../components/ApiForm'

const email={
  name:'email',
  label:'Email address',
  type:'email'
}

const password={
  name:'password',
  label:'Password',
  type:'password',
  maxLength:128
}

export default function Authentication({page}){
  if(page==='register'){
    return (
      <ApiForm
        title="Register Admin"
        description="Create a company and its initial administrator."
        path="/auth/register"
        fields={[
          {
            name:'full_name',
            label:'Full name',
            minLength:2,
            maxLength:100
          },
          email,
          {
            name:'tenant_name',
            label:'Company name',
            minLength:2,
            maxLength:100
          },
          {...password,minLength:12},
          {
            name:'accept_terms',
            label:'I accept the terms and conditions',
            type:'checkbox'
          }
        ]}
      />
    )
  }

  if(page==='verification'){
    return (
      <>
        <ApiForm
          title="Verify Email"
          description="Enter the six-digit OTP received by email."
          path="/auth/verify-email"
          fields={[
            email,
            {
              name:'otp',
              label:'Verification OTP',
              type:'password',
              pattern:'[0-9]{6}',
              maxLength:6
            }
          ]}
        />

        <ApiForm
          title="Resend Verification"
          description="Request a new verification code."
          path="/auth/resend-verification"
          fields={[email]}
        />
      </>
    )
  }

  if(page==='login'){
    return (
      <>
        <ApiForm
          title="Password Login"
          description="Authenticate an existing active user."
          path="/auth/login"
          fields={[email,password]}
          extra={{mfa_code:null}}
          saveTokens={true}
        />

        <div className="panel">
          <h2>Authentication flow</h2>
          <p>Credentials → Account validation → Password verification
          → Authentication session → JWT and refresh token.</p>
          <div className="notice">
            MFA-enabled accounts cannot complete login through this
            simplified form.
          </div>
        </div>
      </>
    )
  }

  return (
    <section className="panel">
      <h2>Email OTP Login</h2>
      <div className="notice">
        This authentication method is pending backend implementation.
        Registration email verification is available separately.
      </div>
    </section>
  )
}
