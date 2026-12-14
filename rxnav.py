'''
This script retrieves data from RxNAV REST API for unique NDCs in EMR and Invoice dataset and constructs a lookup table. Exceptions are logged to a text file.
'''

#Import statements
import numpy as np
import pandas as pd
import requests
from tqdm.auto import tqdm

from refresh_data import clean_cols, clean_id

#Functions
def write_log(log_list, log_file):
    with open(log_file, 'a') as f:
        for log in log_list:
            f.write(log + '\n')

def rxcui_from_ndc(ndc11:str,session):
    result = {'ndc':ndc11,'rxcui':None,'name':None}
    #Get status from NDC
    r = session.get(
    f"https://rxnav.nlm.nih.gov/REST/ndcstatus.json?ndc={ndc11}",
    timeout=30,
    )
    warnings = []
    if r.status_code != 200:
        warnings.append(f'Failed to retrieve related rxcui for {ndc11}. Status code: {r.status_code}\n')
        return result
    status = r.json().get("ndcStatus", {})
    result['name'] = status.get("conceptName") or np.nan
    #Get ACTIVE rxcui from NDC history
    history = status.get('ndcHistory', []) if status.get('ndcHistory') else []
    #If multiple history entries, take the first one and log a warning
    if history and len(history) > 1:
         warnings.append(f'Multiple history entries for NDC {ndc11}: {result['name']} active rxcui will be taken from the first entry\n')
    result['rxcui'] = history[0]['activeRxcui'] if history else None
    #save warnings to text file
    write_log(warnings, 'data/rxcui_warnings.txt')
    return result

#Term type (TTY) definitions: https://www.nlm.nih.gov/research/umls/rxnorm/docs/appendix5.html
def ttys_from_rxcui(rxcui, tty_list: list,session):
    result = {'rxcui': rxcui}
    for tty in tty_list:
        result[tty] = None
        result[f'{tty}_name'] = None
    #Request related for RXCUI
    tty_upper = [x.upper() for x in tty_list]
    rxcui = str(rxcui)
    r = session.get(
        f"https://rxnav.nlm.nih.gov/REST/rxcui/{rxcui}/related.json?tty={'+'.join(tty_upper)}",
    timeout=30,
    )
    #If request fails, return None for all TTYs and log a warning
    warnings = []
    if r.status_code != 200:
        warnings.append(f'Failed to retrieve related rxcui for {rxcui}. Status code: {r.status_code}\n')
        return result
    #Parse related groups from response for each TTY
    cg = r.json().get('relatedGroup',{}).get('conceptGroup',[])
    for g in cg:
        tty = g.get('tty').lower() or None
        #if multiple conceptProperties entries, take the first one
        cp = g.get('conceptProperties') or None
        if cp is not None:
            name, tty_rxcui = cp[0].get('name'), cp[0].get('rxcui')
        else: name, tty_rxcui = None, None
        result[f'{tty}_name'] = name
        result[tty] = tty_rxcui
    write_log(warnings, 'data/tty_warnings.txt')
    #lowercase all keys for consistency
    result = {k.lower():v for k,v in result.items()}
    return result


#Main
def main():
    #Load invoices
    invoice_df = pd.read_pickle('data/invoice_df_clean.pkl')
    mar_df = pd.read_pickle('data/disp_ord_mar_df.pkl')

    #Get unique ndc11s from the data
    ndc_unique = list(set(invoice_df.ndc_upc_number_raw))
    ndc11_unique = []
    for ndc in ndc_unique:
        try: #cast to numeric, if possible
            #keeps true NDC's, drops nans, UMHS-placeholder strings
            ndc = int(ndc)
            ndc = str(ndc).zfill(11)
            ndc11_unique.append(ndc)
        except (TypeError, ValueError, OverflowError):
            continue

    #Load prior dataframe, or create empty if none
    try:
        ndc_tty = pd.read_pickle('data/ndc_tty.pkl')
    except FileNotFoundError:
        ndc_tty = pd.DataFrame(
            columns=['ndc', 'rxcui', 'name', 'scdc', 'scdc_name', 'scd', 'scd_name'])
    ndc_tty['ndc'] = ndc_tty['ndc'].astype(str).str.zfill(11)

    #Get NDCs to lookup in RXNav
    ndc_tolookup = set(pd.Series(list(ndc11_unique)).dropna()) - set(ndc_tty['ndc'].dropna())
    new_rows = pd.DataFrame(ndc_tolookup,columns=['ndc'])
    if len(new_rows)>0:
        ndc_tty = pd.concat([ndc_tty, new_rows], ignore_index=True)
    #Lookup missing rxcui from NDC
    session = requests.session()
    no_rxcui_mask = ndc_tty.ndc.notna() & (ndc_tty.rxcui.isna() | ndc_tty.name.isna()) #had NDC, but rxcui or concept name missing
    tqdm.pandas(desc="Requesting missing rxcuis from RXNav")
    fill_vals = ndc_tty.loc[no_rxcui_mask,'ndc'].progress_apply(
        rxcui_from_ndc,session=session)
    fill_vals = pd.DataFrame(fill_vals.tolist(),index=fill_vals.index)
    ndc_tty.loc[no_rxcui_mask,['rxcui','name']] = fill_vals[['rxcui','name']]

    #Get missing rxcui to lookup from mar_df
    rxcui_tolookup = set(mar_df['ndc_rxcui'].dropna()) - set(ndc_tty['rxcui'].dropna())
    new_rows = pd.DataFrame(rxcui_tolookup,columns=['rxcui'])
    if len(new_rows)>0:
        ndc_tty = pd.concat([ndc_tty, new_rows], ignore_index=True)

    #Lookup missing TTY's
    ttyl = ['scdc','scd']
    no_tty_mask = ndc_tty.rxcui.notna() & ndc_tty[ttyl].isna().any(axis=1) #has rxcui but missing at least one tty
    tqdm.pandas(desc="Requesting missing tty's from RXNav")
    cols = ttyl+[f'{tty}_name' for tty in ttyl]
    fill_vals = ndc_tty.loc[no_tty_mask,'rxcui'].progress_apply(
        ttys_from_rxcui,tty_list = ttyl,session=session)
    fill_vals = pd.DataFrame(fill_vals.tolist(),index=fill_vals.index)
    ndc_tty.loc[no_tty_mask,cols] = fill_vals

    #Clean before saving
    ndc_tty = clean_cols(ndc_tty)
    ndc_tty[['ndc','scd','scdc']] = ndc_tty[['ndc','scd','scdc']].map(clean_id)

    #Save file
    ndc_tty.to_csv('data/ndc_tty.csv', index=False)
    ndc_tty.to_pickle('data/ndc_tty.pkl')
    print('ndc_tty.pkl saved to data folder')

    return ndc_tty


if __name__ == "__main__":
    main()
