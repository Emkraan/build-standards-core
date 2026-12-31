// The trusted devices card of Device access (Platform, Host and access, DESIGN.md 12.111): the devices that stay signed in over https, when each was last
// used and when its trust ends, a Sign out per row and Sign out all, each confirmed. It exists only when the provider has the trusted methods, and from a
// proxied request it shows nothing but the host only note. The core never sees a token.
import type { TableColumn } from '@kit'
import { Alert, Button, Card, CardHead, EmptyState, Table, useConfirm } from '@kit'
import { useState } from 'react'
import type { PhoneTrustedDevice } from '../lib/data'
import { postPhoneSignOut, postPhoneSignOutAll, relTime, usePhoneLan, usePhoneTrusted } from '../lib/data'
import { hasLogin } from '../lib/phoneLan'
import {
  SIGN_OUT_ALL_BODY,
  SIGN_OUT_ALL_TITLE,
  SIGN_OUT_BODY,
  signedOutMessage,
  signOutTitle,
  TRUSTED_EMPTY,
  TRUSTED_NOTE,
  TRUSTED_TITLE,
  trustedUntil,
} from '../lib/phoneTrusted'

const text = (e: unknown) => String(e).replace(/^Error: /, '')

export default function PhoneTrusted() {
  const { data, error, refresh } = usePhoneTrusted()
  const { data: lanData } = usePhoneLan()
  const { confirm, dialog } = useConfirm()
  const [msg, setMsg] = useState('')
  if (!data) return error ? <Alert tone="danger">The trusted devices section did not load: {error}</Alert> : null
  if (!data.available) return null
  if (data.host_only) return null // the page shows the one host only note
  if (data.error) return <Alert tone="danger">{data.error}. This is not the same as no device being trusted.</Alert>
  const lan = lanData?.available ? lanData.lan : null
  if (lan && !hasLogin(lan) && data.devices.length === 0) return null // no login exists, so no device can ever be listed here
  const out = async (title: string, body: string, run: () => Promise<number | null>) => {
    const ok = await confirm({ title, body, confirmLabel: 'Sign out', danger: true })
    if (!ok) return
    try {
      setMsg(signedOutMessage(await run()))
      refresh()
    } catch (e) {
      setMsg(text(e))
    }
  }
  const columns: TableColumn<PhoneTrustedDevice>[] = [
    { key: 'label', header: 'Device', value: (d) => d.label, render: (d) => <strong>{d.label}</strong> },
    { key: 'last', header: 'Last used', value: (d) => d.last_used ?? '', render: (d) => (d.last_used ? relTime(d.last_used) : 'unknown') },
    { key: 'exp', header: 'Trusted until', value: (d) => d.expires ?? '', render: (d) => trustedUntil(d.expires) },
    {
      key: 'act',
      header: 'Actions',
      hideHeader: true,
      sortable: false,
      value: () => '',
      render: (d) => (
        <Button
          size="sm"
          variant="secondary"
          onClick={() =>
            out(signOutTitle(d.label), SIGN_OUT_BODY, async () => {
              await postPhoneSignOut(d.id)
              return 1
            })
          }
        >
          Sign out
        </Button>
      ),
    },
  ]
  return (
    <Card>
      <CardHead
        title={TRUSTED_TITLE}
        controls={
          data.devices.length > 0 ? (
            <Button size="sm" variant="secondary" onClick={() => out(SIGN_OUT_ALL_TITLE, SIGN_OUT_ALL_BODY, async () => (await postPhoneSignOutAll()).count)}>
              Sign out all
            </Button>
          ) : undefined
        }
      />
      <Table
        mobile="cards"
        caption={TRUSTED_TITLE}
        columns={columns}
        rows={data.devices}
        rowKey={(d) => d.id}
        defaultSort={null}
        empty={<EmptyState title={TRUSTED_EMPTY} />}
      />
      {data.truncated > 0 && <p className="infra-muted">Showing the first {data.devices.length} of {data.devices.length + data.truncated}.</p>}
      <p className="infra-muted">{TRUSTED_NOTE}</p>
      {msg && <p role="status">{msg}</p>}
      {dialog}
    </Card>
  )
}
