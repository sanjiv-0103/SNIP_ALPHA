
import ApiForm from '../components/ApiForm'

const invitationId={
  name:'invitation_id',
  label:'Invitation ID',
  type:'number',
  min:1
}

export default function MagicLink(){
  return (
    <>
      <ApiForm
        title="Invite User"
        description="Send a single-use invitation to a company teammate. Admin authentication is required."
        path="/auth/invite"
        fields={[
          {
            name:'full_name',
            label:'Full name',
            minLength:2,
            maxLength:100
          },
          {
            name:'email',
            label:'Company email',
            type:'email'
          },
          {
            name:'role',
            label:'Company role',
            options:['COORDINATOR','MEMBER','VIEWER'],
            default:'MEMBER'
          },
          {
            name:'expires_in_hours',
            label:'Invitation expiry in hours',
            type:'number',
            options:[24,48,168],
            default:48
          },
          {
            name:'personal_note',
            label:'Personal note',
            optional:true,
            maxLength:500
          }
        ]}
      />

      <ApiForm
        title="Accept Invitation"
        description="Use the invitation token received through email and create a password."
        path="/auth/accept-invite"
        fields={[
          {
            name:'invitation_token',
            label:'Invitation token',
            type:'password',
            maxLength:128
          },
          {
            name:'password',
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
        saveTokens={true}
      />

      <div className="forms-grid">
        <ApiForm
          title="Resend Invitation"
          description="Issue a new invitation link."
          path="/auth/resend-invite"
          fields={[invitationId]}
        />

        <ApiForm
          title="Revoke Invitation"
          description="Invalidate an outstanding invitation."
          path="/auth/revoke-invite"
          fields={[
            invitationId,
            {
              name:'reason',
              label:'Revocation reason',
              minLength:3,
              maxLength:500
            }
          ]}
        />
      </div>
    </>
  )
}
