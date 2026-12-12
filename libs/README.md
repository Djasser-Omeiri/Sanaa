# libs

`sanaa_common`: the only code shared by the services (base model, errors, permissions,
pagination, photo links, the internal permission, `call_service`, the test token helper).
Every service installs it; nobody changes it without Djasser.

**Owner:** Djasser (task M2.2). Empty until then.
