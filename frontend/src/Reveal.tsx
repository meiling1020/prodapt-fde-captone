import { useEffect, useState, type FormEvent } from "react"
import { api } from "./api"

type LicenceScan = { status: string; identifier?: string; expiry?: string }

type RevealedEvidence = {
  value: string | null; image_png_base64?: string; previous_image_png_base64?: string
  ocr?: { current?: LicenceScan; prior?: LicenceScan }
}

const revealFields = {
  phone: { purpose: "verify_contact", show: "Reveal phone", hide: "Hide identifier", error: "Couldn’t reveal the phone number. Refresh the queue and try again." },
  licence: { purpose: "verify_licence", show: "Reveal licence", hide: "Hide licence", error: "Licence reveal unavailable." },
} as const

export function Reveal({ reference, field }: { reference: string; field: keyof typeof revealFields }) {
  const labels = revealFields[field]
  const [evidence, setEvidence] = useState<RevealedEvidence>()
  const [notice, setNotice] = useState("")
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!evidence) return
    // A reveal is transient and is hidden when the reviewer leaves the tab.
    const hide = () => setEvidence(undefined)
    const timer = window.setTimeout(hide, 15000)
    document.addEventListener("visibilitychange", hide)
    return () => {
      window.clearTimeout(timer)
      document.removeEventListener("visibilitychange", hide)
    }
  }, [evidence])

  async function show(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setEvidence(undefined)
    setNotice("")
    setBusy(true)
    try {
      const result = await api<RevealedEvidence>("/review/" + encodeURIComponent(reference) + "/reveal",
        { field, purpose: labels.purpose,
          ...(field === "licence" && { include_image: true, include_previous: true }) })
      if (!document.hidden) setEvidence(result)
    } catch {
      setNotice(labels.error)
    } finally {
      setBusy(false)
    }
  }

  return <form className="review-controls" onSubmit={show}>
    <button className="outline" disabled={busy || !!evidence}>
      {labels.show}
    </button>
    {evidence && <div className={field === "licence" ? "revealed-licence" : undefined}>
      {field === "phone" && <output aria-label="synthetic phone">{evidence.value}</output>}{" "}
      <button className="outline" type="button" onClick={() => setEvidence(undefined)}>
        {labels.hide}
      </button>
      {field === "licence" && <div className="revealed-licence-images">
        {[
          { caption: "Current licence", image: evidence.image_png_base64, scan: evidence.ocr?.current },
          { caption: "Previous licence", image: evidence.previous_image_png_base64, scan: evidence.ocr?.prior },
        ].map(({ caption, image, scan }) => image && <figure className="licence-image" key={caption}>
          <figcaption>{caption}</figcaption>
          <img src={`data:image/png;base64,${image}`}
            alt={`Revealed ${caption.toLowerCase()}`} width={1440} height={960} />
          <dl className="licence-ocr" aria-label={`${caption} OCR result`}>
            <dt>OCR result</dt>
            <dd>{scan?.status === "readable" ? "Readable" : scan?.status === "unreadable" ? "Unreadable" : "Unavailable"}</dd>
            {scan?.identifier && <><dt>Licence number</dt><dd>{scan.identifier}</dd></>}
            {scan?.expiry && <><dt>Expiry date</dt><dd>{scan.expiry}</dd></>}
          </dl>
        </figure>)}
      </div>}
    </div>}
    {notice && <p role="alert">{notice}</p>}
  </form>
}
