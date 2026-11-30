'''
This script cleans up invoice_df.csv downloaded by refresh_data.py. Strength, volume,
concentration, and package sizes are parsed from product descriptions. Missing descriptions 
are first fecthed from RxNav.
'''
#------------------------Import Statements------------------------
import requests
import re
import numpy as np
import pandas as pd
import refresh_data

#------------------------Objects----------------------------------
pattern_nbr = r'\d+\.*\d*\s*' #Float or int; w/ or w/o trailing white space
pattern_ml = fr'{pattern_nbr}[Mm][Ll]'
pattern_strength = fr'({pattern_nbr})\[a-z]]*'
pattern_units = pattern_strength = fr'{pattern_nbr}([a-z]*)'
units_dose = ['mg','gm','mcg','un','mu','m un','usp','meq','mm','mmol','u','iu'] 
units_package = ['vl'] #may not use TODO: drop if not used
units_multiplier = ['ct','x','pk']
units_volume = ['oz','ml']

#------------------------Functions--------------------------------
def conceptname_from_ndc(df):
    #Get rxcuis without description: numeric only or nan
    num_desc = pd.to_numeric(df.rx_description,errors='coerce')
    num_desc_mask = num_desc.notna()
    nan_des_mask = df.rx_description.isna()
    no_desc = num_desc_mask | nan_des_mask

    #Get unique ndcs to lookup
    ndc_to_lookup = df.loc[no_desc]['ndc_upc_number_raw'].dropna().astype(int).unique()
    print(f'Looking up {len(ndc_to_lookup)} NDCs')

    for ndc in ndc_to_lookup:
        
        #Get concept name from 11-digit NDC
        ndc11 = str(ndc).zfill(11)
        r = requests.get(
            f"https://rxnav.nlm.nih.gov/REST/ndcstatus.json?ndc={ndc11}",
            timeout=30,
        )
        status = r.json().get("ndcStatus", {})
        concept_name = status.get("conceptName") or np.nan
        if concept_name != np.nan:
            print(f'Added {concept_name} to rx descriptions')
        #Update rows containing NDC
        mask = df[df.ndc_upc_number_raw==ndc].index
        df.loc[mask,'rx_description'] = concept_name
        df.loc[mask,'desc_source'] = 'rxnav'

    return df

def extract_units(descriptions,unit_list,numeric=False):
    #Sort units by length to avoid premature matching on shorter abbreviations
    unit_list = sorted(unit_list, key=len, reverse=True)
    #join all units in list to one regex pattern
    pattern = '|'.join([re.escape(x) for x in unit_list])
    if numeric: #extract number
        result = descriptions.str.extract(rf'({pattern_nbr})\s*(?:{pattern})')
    else: #extract label
        result = descriptions.str.extract(rf'{pattern_nbr}\s*({pattern})')
    return result

def extract_multipliers(descriptions,unit_list):
    #Sort units by length to avoid premature matching on shorter abbreviations
    unit_list = sorted(unit_list, key=len, reverse=True)
    #join all units in list to one regex pattern
    pattern = '|'.join([re.escape(x) for x in unit_list])
    multi = descriptions.str.extractall(fr'({pattern_nbr})\s*(?:{pattern})').unstack()[0]
    #If multiple multipliers exist, get product (eg 5x5x2ml pack --> 5*5)
    multi = multi.astype(float).fillna(1).prod(axis=1)
    return multi

#------------------------Main------------------------------------
def main():

    #Load invoices
    #TODO: import load_invoices from refresh.py or move to this script to query directly
    #TODO: call standardise_units
    df = pd.read_csv('data/invoice_df.csv')
    df = df[df.ndc_upc_number_raw.notna()] #drop non items (fees, etc)
    print(f'Unique product descriptions: {df['rx_description'].nunique()}')

    #Fill missing descriptions  
    df['desc_source'] = 'invoice'
    df = conceptname_from_ndc(df)
   
    #work with cleaned descriptions
    descriptions = df.rx_description.str.lower().str.strip().fillna('')

    #generate possible concentrations from dose/volume combinations
    units_concentration = ['%']
    for ud in units_dose:
        for uv in units_volume:
            units_concentration.append(f'{ud}/{uv}')
            units_concentration.append(f'{ud} / {uv}')
            units_concentration.append(f'{ud}-{uv}')

    #Extract features from descriptions
    all_units = [(units_dose,'units_dose'),
             (units_concentration,'units_concentration'),
             (units_volume,'units_volume')]
    
    for unit_list, name in all_units:
        df[name] = extract_units(descriptions,unit_list)
        name_2 = name.split('_')[1]
        df[name_2] = extract_units(descriptions,unit_list,numeric=True)

    #Recalculate dose from concentration and volume
    #(overrites if dose incorrectly matched from concentration)
    conc_mask = df.concentration.notna()
    vol_mask = df.volume.notna()
    conc_vol_mask = conc_mask & vol_mask
    df[['dose','concentration','volume']] = df[['dose','concentration','volume']].apply(pd.to_numeric,errors='coerce')
    df.loc[conc_vol_mask,'dose'] = df.loc[conc_vol_mask,'concentration'] * df.loc[conc_vol_mask,'volume']

    #Get multipack features
    df['qty_multiplier'] = extract_multipliers(descriptions,units_multiplier)

    #Save file
    df.to_csv('data/invoice_df_clean.csv',index=False)
    print('Cleaned file saved')

if __name__ == '__main__':
    main()


    