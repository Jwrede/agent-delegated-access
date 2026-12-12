// Reset to the seed data, so every measured run starts from the same ERP state.
const cds = require('@sap/cds')

const NAMES = ['Audit', 'Orders', 'Customers']
let snapshot = null

async function take() {
  const db = cds.entities('sales')
  const s = {}
  for (const n of NAMES) s[n] = await SELECT.from(db[n])
  return s
}

module.exports = class AdminService extends cds.ApplicationService {
  init() {
    this.on('reset', async () => {
      const db = cds.entities('sales')
      if (!snapshot) snapshot = await take()
      for (const n of NAMES) await DELETE.from(db[n])
      for (const n of [...NAMES].reverse()) if (snapshot[n].length) await INSERT.into(db[n]).entries(snapshot[n])
      return true
    })
    return super.init()
  }
}

cds.on('served', async () => { snapshot = await take() })
