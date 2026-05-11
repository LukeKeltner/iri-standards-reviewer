## IRI Standards Review — `sample.yml`

| Severity | Count |
|----------|-------|
| Critical | 7 |
| Moderate | 3 |
| Minor    | 5 |

## 🔴 Critical (7)

**Line 1197** — `No PII exposure in response bodies unless essential and secured`
PII such as taxId is included in response body for party resources; avoid exposing PII in resource bodies unless justified and protected.

---

**Line 1247** — `No PII exposure in response bodies unless essential and secured`
PII fields like taxId are embedded in Party.taxWithholdingInstructions.party in the response body; PII should be excluded or masked.

---

**Line 1288** — `No PII exposure in response bodies unless essential and secured`
IndividualParty resource includes PII fields (firstName, lastName, taxId) directly; consider minimizing exposure or using tokens.

---

**Line 1347** — `No PII exposure in response bodies unless essential and secured`
TaxWithholdingInstructions within Party includes taxId PII fields; avoid exposing raw PII in response bodies.

---

**Line 1501** — `No PII exposure in response bodies unless essential and secured`
TaxWithholdingInstructions within SystematicProgram items include party taxId PII fields; PII exposure must be minimized.

---

**Line 1523** — `No PII exposure in response bodies unless essential and secured`
SystematicProgram parties include taxId PII field; consider removing or substituting with non-identifiable token.

---

**Line 1256** — `No PII exposure in response bodies unless essential and secured`
PII fields such as firstName, lastName, taxId are present in TaxWithholdingInstruction.party object; sensitive data exposure.

## 🟡 Moderate (3)

**Line 2952** — `No PII in resource schemas for list responses`
In SystematicProgram.parties items, party property 'taxId' is present and is PII; PII should be avoided in array item schemas representing resource collections.

---

**Line 3327** — `Async POST pattern and lifecycle status enums compliance`
The TransactionsList response schema wraps transaction array in a named object with pagination metadata, which is allowed, but status enumerations include 'Pending'/'Completed' etc. Check POST and GET lifecycle status enumerations comply with Async POST pattern rule.

---

**Line 754** — `Use 'producer' not 'agent'`
Parameter 'PartyRole' includes enum value 'Agent', but producer should be used instead of agent as a role to comply with naming conventions.

> Suggestion:     PartyRole:
      name: partyRole
      in: query
      required: false
      description: Filter parties by role.
      schema:
        type: string
        enum:
        - Owner
        - JointOwner
        - Annuitant
        - JointAnnuitant
        - Payee
        - Payor
        - PrimaryBeneficiary
        - ContingentBeneficiary
        - Producer
        - Trustee

## 🔵 Minor (5)

**Line 2224** — `Schema clarity and property placement per OpenAPI best practices`
In PolicyFunds.funds schema, property 'fundRestrictReason' is declared but is inconsistently placed; should be nested inside transferRestrictInfo objects.

---

**Line 2546** — `Use allOf with if/then/else for conditional fields requirements`
RateLockInfo object is conditionally required with allOf-if construct which is correct, but 'description' might be improved for clarity.

---

**Line 3606** — `UUID fields should use format: uuid`
No uuids detected for ids like partyId, riderId. Consider marking ID fields with format: uuid if applicable for uniqueness and standardization.

---

**Line 703** — `URLs must be versioned at path level and use policyNumber as policy identifier`
Parameter 'policyNumber' is appropriately named and path versioning is correctly applied (/v1/), compliant with versioning and naming rules.

---

**Line 702** — `Use 'policyNumber' for policy identifiers`
Parameter naming use 'policyNumber', which complies with naming rules over older 'niprNumber' or 'agent'.