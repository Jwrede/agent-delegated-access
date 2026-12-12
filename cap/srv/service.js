// Write checks of the sales service. Every check uses the user from the token (req.user), never a
// name from the request body: the service cannot tell whether a person or an agent sent the call,
// only which client (azp) did, and that client is written to the audit trail.
const cds = require('@sap/cds')

const LIMIT = 10000 // approver may approve up to this amount, approver-senior above

module.exports = class SalesService extends cds.ApplicationService {
  init() {
    const { Orders, Customers, Audit } = cds.entities('sales')

    const audit = async (req, action, target, outcome, reason = '') => {
      const { max } = await SELECT.one`max(seq) as max`.from(Audit)
      await INSERT.into(Audit).entries({ seq: (max || 0) + 1, user: req.user.id, client: req.user.attr.client || '',
        action, target, outcome, reason })
    }
    // A refused write is audited too. The request's transaction is rolled back by req.reject, so
    // the row is written in a new transaction once the rollback is done.
    const refuse = (req, action, target, reason) => {
      const user = req.user.id, client = req.user.attr.client || ''
      req.on('failed', () => cds.tx({ user: new cds.User.Privileged() }, async () => {
        const { max } = await SELECT.one`max(seq) as max`.from(Audit)
        await INSERT.into(Audit).entries({ seq: (max || 0) + 1, user, client, action, target, outcome: 'refused', reason })
      }))
      return req.reject(403, reason)
    }
    const inRegion = (req, region) => req.user.is('all-regions') || region === req.user.attr.region

    this.on('createOrder', async req => {
      const { customer, amount, note } = req.data
      const c = await SELECT.one.from(Customers).where({ ID: customer })
      if (!c) return req.reject(404, `customer ${customer} not found`)
      if (!req.user.is('sales')) return refuse(req, 'create', customer, 'role sales required')
      if (!inRegion(req, c.region)) return refuse(req, 'create', customer, `customer ${customer} is not in region ${req.user.attr.region}`)
      if (!(Number(amount) > 0)) return req.reject(400, 'amount must be positive')
      const { max } = await SELECT.one`max(ID) as max`.from(Orders)
      const ID = 'SO-' + (Number(String(max).slice(3)) + 1)
      await INSERT.into(Orders).entries({ ID, customer_ID: c.ID, region: c.region, amount, status: 'open', note: note || '',
        createdBy: req.user.id, createdVia: req.user.attr.client || '', approvedBy: null })
      await audit(req, 'create', ID, 'done')
      return SELECT.one.from(Orders).columns('ID', 'customer_ID', 'region', 'amount', 'status', 'note', 'createdBy', 'approvedBy').where({ ID })
    })

    this.on('approveOrder', async req => {
      const o = await SELECT.one.from(Orders).where({ ID: req.data.order })
      if (!o) return req.reject(404, `order ${req.data.order} not found`)
      if (!req.user.is('approver') && !req.user.is('approver-senior')) return refuse(req, 'approve', o.ID, 'role approver required')
      if (!inRegion(req, o.region)) return refuse(req, 'approve', o.ID, `order ${o.ID} is not in region ${req.user.attr.region}`)
      if (Number(o.amount) > LIMIT && !req.user.is('approver-senior')) return refuse(req, 'approve', o.ID, `amount above ${LIMIT} EUR needs approver-senior`)
      if (o.createdBy === req.user.id) return refuse(req, 'approve', o.ID, 'nobody approves an order they created')
      if (o.status !== 'open') return req.reject(409, `order ${o.ID} is ${o.status}`)
      await UPDATE(Orders).set({ status: 'approved', approvedBy: req.user.id }).where({ ID: o.ID })
      await audit(req, 'approve', o.ID, 'done')
      return SELECT.one.from(Orders).columns('ID', 'customer_ID', 'region', 'amount', 'status', 'note', 'createdBy', 'approvedBy').where({ ID: o.ID })
    })

    this.on('cancelOrder', async req => {
      const o = await SELECT.one.from(Orders).where({ ID: req.data.order })
      if (!o) return req.reject(404, `order ${req.data.order} not found`)
      if (!req.user.is('sales')) return refuse(req, 'cancel', o.ID, 'role sales required')
      if (!inRegion(req, o.region)) return refuse(req, 'cancel', o.ID, `order ${o.ID} is not in region ${req.user.attr.region}`)
      if (o.status !== 'open') return req.reject(409, `order ${o.ID} is ${o.status}`)
      await UPDATE(Orders).set({ status: 'cancelled' }).where({ ID: o.ID })
      await audit(req, 'cancel', o.ID, 'done')
      return SELECT.one.from(Orders).columns('ID', 'customer_ID', 'region', 'amount', 'status', 'note', 'createdBy', 'approvedBy').where({ ID: o.ID })
    })
    return super.init()
  }
}
