namespace sales;

entity Customers {
  key ID     : String(10);
      name   : String(80);
      region : String(10);
}

entity Orders {
  key ID         : String(10);
      customer   : Association to Customers;
      region     : String(10);
      amount     : Decimal(12, 2);
      status     : String(12); // open, approved, cancelled
      note       : String(500);
      createdBy  : String(60);
      createdVia : String(60);
      approvedBy : String(60);
}

// one row per write attempt, allowed or refused: who (user from the token), through which client (azp)
entity Audit {
  key seq     : Integer;
      user    : String(60);
      client  : String(60);
      action  : String(20);
      target  : String(10);
      outcome : String(10);
      reason  : String(200);
}
