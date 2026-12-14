'''
This script downloads invoices from PharmDW and cleans them. Strength, volume,
concentration, and package sizes are parsed from product descriptions. Missing descriptions
are first fetched from the FDA NDC API.
'''
#------------------------Import Statements------------------------
import re

import pandas as pd
import requests

import refresh_data
from refresh_data import clean_id
import private
from private import sites_accounts

#------------------------Objects----------------------------------
pattern_nbr = r'\d+\.*\d*\s*' #Float or int; w/ or w/o trailing white space
units_dose = ['mg','gm','mcg','un','mu','m un','usp','meq','mm','mmol','u','iu']
units_multiplier = ['ct','x','pk']
units_volume = ['oz','ml']

#generate possible concentrations from dose/volume combinations
units_concentration = ['%']
for ud in units_dose:
    for uv in units_volume:
        units_concentration.append(f'{ud}/{uv}')
        units_concentration.append(f'{ud} / {uv}')
        units_concentration.append(f'{ud}-{uv}')

all_units = [(units_dose,'units_dose'),
             (units_concentration,'units_concentration'),
             (units_volume,'units_volume')]


q_invoices =  f'''
    select
        inv.invoice_date,
        inv.invoice_number,
        inv.ship_quantity,
        inv.ndc_upc_number_raw,
        inv.account_type,
        inv.rx_description,
        inv.ship_to_name,
        inv.customer_star_account_number,
        inv.unit_price,
        inv.unit_or_basis_of_measurement_code,
        inv.rxcui,
        inv.ner_rxcui,
        inv.ndc_rxcui
    from
        PharmDW.MART.finance__abc_invoices_joined_rxnorm inv
    where
    inv.customer_star_account_number in ({private.accounts})
    '''


#------------------------Functions--------------------------------

def packaging_from_ndc(df,session):
    #Get unique ndcs to lookup
    clean_ndcs = df['ndc_upc_number_raw'].dropna().apply(clean_id).str.zfill(11)
    ndc_to_lookup = clean_ndcs.unique()
    print(f'Looking up packaging for {len(ndc_to_lookup)} NDCs')

    rows = []
    for ndc in ndc_to_lookup:
        result = {'ndc': ndc, 'package_desc': ''}
        parts = [ndc[:5].lstrip('0'),ndc[5:9].lstrip('0'),ndc[9:]]
        fda_ndc = '-'.join(parts)
        url = f'https://api.fda.gov/drug/ndc.json?search=packaging.package_ndc:"{fda_ndc}"'
        r = session.get(url)
        if r.status_code != 200:
            continue

        data = r.json()
        packages = data.get('results')[0].get('packaging')
        matched_pack = [p for p in packages if p['package_ndc']==fda_ndc]
        if len(matched_pack)>0:
            result['package_desc'] = matched_pack[0]['description']
            rows.append(result)

    ndc_desc_df = pd.DataFrame(rows)
    df = pd.merge(df,ndc_desc_df,left_on='ndc_upc_number_raw',right_on='ndc',how='left')
    return df


def extract_units(descriptions:pd.Series,
                  unit_list:list,
                  numeric=False):
    '''Extracts values or units from series. Numeric True for values, False for unit string'''
    #Start with cleaned description list
    descriptions = descriptions.str.lower().str.strip().fillna('')
    #Sort units by length to avoid premature matching on shorter abbreviations
    unit_list = sorted(unit_list, key=len, reverse=True)
    #join all units in list to one regex pattern
    pattern = '|'.join([re.escape(x) for x in unit_list])
    if numeric: #extract number
        result = descriptions.str.extract(rf'({pattern_nbr})\s*(?:{pattern})')
        result = result.apply(pd.to_numeric,errors='coerce')
    else: #extract label
        result = descriptions.str.extract(rf'{pattern_nbr}\s*({pattern})')
    return result

def extract_all_units(df:pd.DataFrame,
                        descriptions:pd.Series, #column to extract from
                        all_units=all_units):
    '''Iterates over all unit lists using a list of tuples formatted as [(unit,'unit')]'''
    for unit_list, name in all_units:
        df[name] = extract_units(descriptions,unit_list)
        name_2 = name.split('_')[1]
        df[name_2] = extract_units(descriptions,unit_list,numeric=True)
    return df

def extract_multipliers(descriptions,unit_list):
    #Start with clean descriptions
    descriptions = descriptions.str.lower().str.strip().fillna('')
    #Sort units by length to avoid premature matching on shorter abbreviations
    unit_list = sorted(unit_list, key=len, reverse=True)
    #join all units in list to one regex pattern
    pattern = '|'.join([re.escape(x) for x in unit_list])
    multi = descriptions.str.extractall(fr'({pattern_nbr})\s*(?:{pattern})').unstack()[0]
    #If multiple multipliers exist, get product (eg 5x5x2ml pack --> 5*5)
    multi = multi.astype(float).fillna(1).prod(axis=1)
    return multi

def load_invoices():
    engine = refresh_data.get_engine()
    df = refresh_data.sql_to_pkl(q_invoices,engine,'invoice')
    df = df[df.ndc_upc_number_raw.notna()] #drop non items (fees, etc)
    print(f'Unique product descriptions: {df['rx_description'].nunique()}')

    #Get packaging info from FDA
    session = requests.session()
    df = packaging_from_ndc(df,session)
    df.to_pickle('data/invoice_df_raw.pkl')
    return df

def clean_invoice_df(df):
    #clean descriptions
    descriptions = df.rx_description
    #Extract features from descriptions
    df = extract_all_units(df,descriptions,all_units)

    #Recalculate dose from concentration and volume
    #(overwrites if dose incorrectly matched from concentration)
    conc_mask = df.concentration.notna()
    vol_mask = df.volume.notna()
    conc_vol_mask = conc_mask & vol_mask
    df[['dose','concentration','volume']] = df[['dose','concentration','volume']].apply(pd.to_numeric,errors='coerce')
    df.loc[conc_vol_mask,'dose'] = df.loc[conc_vol_mask,'concentration'] * df.loc[conc_vol_mask,'volume']

    #Get multipack features
    df['qty_multiplier'] = extract_multipliers(descriptions,units_multiplier)

    #Standardize units
    df = refresh_data.standardize_units(df,'dose','units_dose')

    #Clean up id numbers
    df[['rxcui','ner_rxcui','ndc_rxcui','ndc_upc_number_raw']] = df[['rxcui','ner_rxcui','ndc_rxcui','ndc_upc_number_raw']].map(clean_id)
    #Map friendly site names to account numbers
    df['site'] = df['customer_star_account_number'].astype(str).str.zfill(9).map(sites_accounts)

    #Get total quantity from invoice line
    qty_fillna_1 = df.qty_multiplier.fillna(1)
    df['dose_per_line_item'] = qty_fillna_1 * df.ship_quantity * df.dose
    df['price_per_line_item'] = qty_fillna_1 * df.ship_quantity * df.unit_price

    #Set dtype for date
    df.invoice_date = pd.to_datetime(df.invoice_date)

    #Save file
    df.to_pickle('data/invoice_df_clean.pkl')
    print('Cleaned file saved')
    return df

#------------------------Main------------------------------------
def main():

    #Load invoices
    df = load_invoices()

    #Fill missing package info from FDA
    #Some descriptions are nan or a number. Create those masks separately then combine with OR logic.
    df['desc_source'] = 'invoice'
    num_desc = pd.to_numeric(df.rx_description,errors='coerce')
    num_desc_mask = num_desc.notna()
    nan_des_mask = df.rx_description.isna()
    no_desc = num_desc_mask | nan_des_mask
    df.loc[no_desc,'rx_description'] = df.loc[no_desc,'package_desc']
    df.loc[no_desc,'desc_source'] = 'FDA'

    #Clean df
    clean_invoice_df(df)

if __name__ == '__main__':
    main()
