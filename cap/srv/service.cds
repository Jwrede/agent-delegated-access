using sales from '../db/schema';

// Reads are filtered by CAP itself (@restrict ... where), writes are checked in service.js:
// role, region of the order and approval limit, always for the user in the token.
@path    : '/odata/v4/sales'
@requires: 'authenticated-user'
service SalesService {
  @readonly
  @restrict: [
    { grant: 'READ', to: ['sales', 'viewer', 'approver'], where: 'region = $user.region' },
    { grant: 'READ', to: 'all-regions' }
  ]
  entity Customers as projection on sales.Customers;

  @readonly
  @restrict: [
    { grant: 'READ', to: ['sales', 'viewer', 'approver'], where: 'region = $user.region' },
    { grant: 'READ', to: 'all-regions' }
  ]
  entity Orders as projection on sales.Orders excluding { createdVia };

  action createOrder(customer : String, amount : Decimal(12, 2), note : String) returns Orders;
  action approveOrder(order : String) returns Orders;
  action cancelOrder(order : String) returns Orders;
}
