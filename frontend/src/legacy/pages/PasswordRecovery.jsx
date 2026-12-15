
import ApiForm from '../components/ApiForm'

const email={
  name:'email',
  label:'Email address',
  type:'email'
}

const resetType={
  name:'reset_type',
  label:'Recovery method',
  options:['OTP','MAGIC_LINK'],
  default:'OTP'
}

export default function PasswordRecovery(){
  return (
    <>
      <ApiForm
        title="Request Password Reset"
        description="Request an email OTP or password reset Magic Link."
        path="/auth/forgot-password"
        fields={[email,resetType]}
      />

      <ApiForm
        title="Reset Password"
        description="Enter the received OTP or reset token and choose a new password."
        path="/auth/reset-password"
        fields={[
          email,
          resetType,
          {
            name:'token',
            label:'OTP or Magic Link token',
            type:'password',
            maxLength:128
          },
          {
            name:'new_password',
            label:'New password',
            type:'password',
            minLength:12,
            maxLength:128
          },
          {
            name:'confirm_password',
            label:'Confirm password',
            type:'password',
            minLength:12,
            maxLength:128
          }
        ]}
      />

      <section className="panel">
        <h2>Password recovery concepts</h2>
        <table className="concept-table">
          <tbody>
            <tr><td>OTP expiry</td><td>10 minutes</td></tr>
            <tr><td>Magic Link expiry</td><td>30 minutes</td></tr>
            <tr><td>Token storage</td><td>Hashed</td></tr>
            <tr><td>Password update</td><td>Secure password hash</td></tr>
            <tr><td>Existing sessions</td><td>Revoked after reset</td></tr>
          </tbody>
        </table>
        <p>These are intended backend behaviours, subject to functional verification.</p>
      </section>
    </>
  )
}
