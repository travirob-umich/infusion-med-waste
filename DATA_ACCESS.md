# Data Access Statement

The clinical, purchasing, and staffing data used in this project belong to Michigan Medicine and are not publicly available. They include protected health information (PHI) and confidential pricing, so they are not distributed with this repository. 
Drug reference data come from public U.S. government APIs and can be accessed by anyone.

## Data sources

| Data | Source and owner | Used for | Access |
|---|---|---|---|
| Medication orders, dispenses, and administration records (from January 1, 2025) | PharmDW, the pharmacy data warehouse, populated from Epic Clarity. Owned by Michigan Medicine. | Predicting doses that are dispensed but not given | Restricted: contains PHI, including medical record numbers |
| Wholesaler invoices | PharmDW. Held by Michigan Medicine; pricing may also be subject to supplier agreements. | Drug cost analysis | Restricted: confidential |
| Pharmacy technician schedule | Internal file, Michigan Medicine | Staffing supply and demand figure | Restricted: internal |
| Drug identifiers and names | [RxNav / RxNorm API](https://lhncbc.nlm.nih.gov/RxNav/), U.S. National Library of Medicine (NLM) | Matching drugs across orders and invoices | Public, no license needed for the endpoints used here |
| Drug package descriptions | [openFDA NDC API](https://open.fda.gov/apis/drug/ndc/), U.S. Food and Drug Administration (FDA) | Filling in missing invoice descriptions | Public |

Only drug codes (NDC and RxCUI) are sent to the public APIs. No patient data are sent.

## Requesting access

Restricted data are available only to people authorized by Michigan Medicine, subject to its privacy, security, and data use requirements. The repository authors cannot grant access or share extracts.

For questions about the data or how to request access, contact: Chris Mannina (machris@umich.edu) or pharm-analytics@med.umich.edu.

## Reproducing the analysis

Authorized users can rebuild the datasets as follows:

1. Create `private.py` in the repository root, defining `DB_CONN_STR`, `pharm_ids`, `accounts`, and `sites_accounts`. This file is excluded from version control and must never be committed.
2. Run `refresh_data.py` to extract orders, dispenses, and administration records.
3. Run `invoice.py` to extract invoices and look up package descriptions from openFDA.
4. Run `rxnav.py` to look up drug identifiers from RxNav.
5. Obtain the technician schedule separately and save it as `data/cpht_schedule.csv`. It is needed only for the staffing figure in `visual_exploration.ipynb`.

Without authorized access, the code can be read but the analysis cannot be reproduced. Results may also change between extracts as source records are updated.

## Licenses and redistribution

- **Michigan Medicine data:** No license to use or redistribute these data is granted by this repository. Do not commit or share the contents of `data/`, or the saved models and train/test sets in `models/`, which are derived from patient records.
- **RxNorm:** RxNorm names and codes (RxCUIs) are in the public domain.See the [RxNav](https://lhncbc.nlm.nih.gov/RxNav/TermsofService.html) and [RxNorm](https://www.nlm.nih.gov/research/umls/rxnorm/docs/termsofservice.html) terms of service.
- **openFDA:** Data are in the public domain. See the [openFDA terms of service](https://open.fda.gov/terms/).

Any license applied to the code in this repository does not extend to the data.

