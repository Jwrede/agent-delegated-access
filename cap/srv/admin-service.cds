using sales from '../db/schema';

@path    : '/odata/v4/admin'
@requires: 'erp-admin'
service AdminService {
  action reset() returns Boolean;
  @readonly entity Orders as projection on sales.Orders;
  @readonly entity Audit as projection on sales.Audit;
}
