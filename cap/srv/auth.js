// Authentication of the sales service: an OAuth 2.0 bearer token issued by Keycloak (realm acme)
// for the audience sales-api, checked locally (RS256 signature against the realm's JWKS, issuer,
// audience, expiry). With ADA_INTROSPECT=1 every request is in addition checked online at the
// introspection endpoint, so a disabled user or an ended session is refused before the token expires.
// The admin service (reset, audit trail) uses basic auth with ADA_ADMIN_PASSWORD; it is for the
// measurement only and is not reachable with a token.
const cds = require('@sap/cds')
const crypto = require('crypto')

const KC = (process.env.ADA_KEYCLOAK_URL || 'http://127.0.0.1:18080').replace(/\/$/, '')
const ISSUER = `${KC}/realms/acme`
const AUDIENCE = 'sales-api'
const INTROSPECT = process.env.ADA_INTROSPECT === '1'
const ADMIN_PW = process.env.ADA_ADMIN_PASSWORD || 'admin'
let keys = null

async function jwks(kid) {
  if (!keys || !keys[kid]) {
    const r = await fetch(`${ISSUER}/protocol/openid-connect/certs`)
    const { keys: list } = await r.json()
    keys = Object.fromEntries(list.filter(k => k.use === 'sig').map(k => [k.kid, crypto.createPublicKey({ key: k, format: 'jwk' })]))
  }
  return keys[kid]
}

const b64 = s => Buffer.from(s, 'base64url')

async function verify(token) {
  const [h, p, sig] = token.split('.')
  if (!sig) throw new Error('malformed token')
  const header = JSON.parse(b64(h))
  if (header.alg !== 'RS256') throw new Error(`alg ${header.alg} not accepted`)
  const key = await jwks(header.kid)
  if (!key) throw new Error('unknown signing key')
  if (!crypto.verify('RSA-SHA256', Buffer.from(`${h}.${p}`), key, b64(sig))) throw new Error('bad signature')
  const c = JSON.parse(b64(p))
  if (c.iss !== ISSUER) throw new Error('wrong issuer')
  const aud = Array.isArray(c.aud) ? c.aud : [c.aud]
  if (!aud.includes(AUDIENCE)) throw new Error(`token is not for ${AUDIENCE}`)
  if (!(c.exp * 1000 > Date.now())) throw new Error('token expired')
  if (INTROSPECT) {
    const r = await fetch(`${ISSUER}/protocol/openid-connect/token/introspect`, {
      method: 'POST', headers: { 'content-type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({ token, client_id: AUDIENCE, client_secret: process.env.ADA_API_SECRET || 'sales-api-dev-secret' })
    })
    const i = await r.json()
    if (!i.active) throw new Error('token not active (introspection)')
  }
  return c
}

module.exports = async (req, res, next) => {
  const h = req.headers.authorization || ''
  try {
    if (h.startsWith('Basic ')) {
      const [u, pw] = Buffer.from(h.slice(6), 'base64').toString().split(':')
      if (u !== 'admin' || pw !== ADMIN_PW || !req.originalUrl.startsWith('/odata/v4/admin')) throw new Error('basic auth only for the admin service')
      req.user = new cds.User({ id: 'admin', roles: ['erp-admin'] })
      return next()
    }
    if (!h.startsWith('Bearer ')) throw new Error('bearer token required')
    const c = await verify(h.slice(7))
    const regions = (c.groups || []).filter(g => g === 'north' || g === 'south')
    req.user = new cds.User({
      id: c.preferred_username || c.sub,
      roles: (c.realm_access && c.realm_access.roles) || [],
      attr: { region: regions[0] || '-', client: c.azp || '' }
    })
    next()
  } catch (e) {
    res.status(401).json({ error: { code: '401', message: e.message } })
  }
}
