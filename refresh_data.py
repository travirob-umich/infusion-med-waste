"""Refreshes the dispense / order / MAR extracts from PharmDW """

#---------------------Import statements---------------------------
import os
import re
import urllib.parse

import numpy as np
import pandas as pd
from sqlalchemy import create_engine

from private import DB_CONN_STR, pharm_ids

#------------------------Make output directory-----------------------
os.makedirs('data', exist_ok=True)

#------------------------Objects------------------------------------

START_DATE = '2025-01-01'

#Friendly pharmacy names
sites_disprx = {'UM CC INFUSION SATELLITE PHARMACY':'RCC',
       'UM CC EAA INFUSION SATELLITE PHARMACY':'EAA',
       'UM CC BRIGHTON INFUSION IVPREP PHARMACY':'BCSC',
       'UM CC WAA INFUSION IVPREP PHARMACY':'WAA',
       'UM CC NORTHVILLE INFUSION IVPREP PHARMACY':'NHC',
       'UM CC INFUSION IVPREP PHARMACY':'RCC',
       'UM CC EAA INFUSION IVPREP PHARMACY':'EAA',
       'UM CC NORTHVILLE INFUSION SATELLITE PHARMACY':'NHC',
       'UM CC WAA INFUSION SATELLITE PHARMACY':'WAA',
       'UM CC BRIGHTON INFUSION SATELLITE PHARMACY':'BCSC',
       'UM CC TAUBMAN INFUSION SATELLITE PHARMACY':'TC',
       'UM CW 7 FLOOR IVPREP (ADULT)':'CW7',
       'UM CW 7 FLOOR SATELLITE (ADULT)':'CW7',
       'UM CW 7 FLOOR IVPREP (PEDIATRIC)':'CW7',
       'UM CW 7 FLOOR SATELLITE (PEDIATRIC)':'CW7'}

ma_list = [ ##Created from document using Claude Opus 5.5, medium effort. Edited manually.
        'arsenic','atezolizumab',
        'bevacizumab-awwb','bleomycin','blinatumomab','bortezomib',
        'carboplatin','carfilzomib','cisplatin','cyclophosphamide','cytarabine','dexamethasone',
        'dacarbazine','daunorubicin','docetaxel','doxorubicin','durvalumab',
        'etoposide',
        'fludarabine','fluorouracil','fosaprepitant','furosemide',
        'gemcitabine',
        'heparin',
        'ifosfamide',
        'mesna',
        'infliximab-dyyb','irinotecan','iron sucrose',
        'leucovorin',
        'mannitol','methotrexate','methylprednisolone','mitomycin',
        'nivolumab',
        'oxaliplatin',
        'paclitaxel','pembrolizumab','pemetrexed',
        'rituximab','rituximab-pvvr',
        'topotecan',
        'vedolizumab','vinblastine', 'vincristine','vinorelbine']



#Standardize units
unit_factor_map = {'ug':0.001,
                   'mcg':0.001,
                   'mg':1,
                   'g':1000,
                   'gm':1000}

unit_map = {'ug':'mg',
            'mcg':'mg',
            'mg':'mg',
            'g':'mg',
            'gm':'mg',
            #not converted
            'syringe': 'syringe',
            'kit': 'kit',
            'un': 'units',
            'units': 'units',
            'tablet': 'tablet',
            'vial': 'vial',
            'vwf': 'vwf',
            'packet': 'packet',
            'mmol': 'mmol',
            'enema': 'enema',
            'capsule': 'capsule',
            'each': 'each',
            'suppository': 'suppository',
            'dose': 'dose',
            'inhaler': 'inhaler',
            'cartridge': 'cartridge',
            'patch': 'patch',
            'iu': 'units', 'u': 'units', 'usp': 'usp', 'ml': 'ml', 'vp': 'vp', np.nan: np.nan}

q_disp = f'''
            select
                disp.DISPDATETIME,
                disp.DISPENSE_ACTION,
                disp.MEDICATION_NAME,
                disp.COMPONENT_MED_NAME,
                disp.CHEMO_FLAG,
                disp.PHARMACY_NAME,
                disp.DISP_DUE_DTTM,
                disp.ORDER_MED_ID,
                disp.DISPENSED_QTY,
                disp.DISPENSED_UNIT
            from TAB.Workload_Dispenses_Clarity disp
            where disp.DISPDATETIME >= '{START_DATE}'
            and disp.PHARMACY_ID in {pharm_ids}
            '''

q_disp2 = f'''
            select distinct
                disp2.order_med_id,
                disp2.major_generic_name
            from VW.Workload_Dispenses_Clarity disp2
            where disp2.DISPDATETIME >= '{START_DATE}'
            and disp2.PHARMACY_ID in {pharm_ids}
            '''

q_orders = f'''
        SELECT
            ord.ORDER_ID,
            ord.MEDICATION_ID,
            cmpt.COMPONENT_MEDICATION_ID,
            cmpt.COMPONENT_TOTAL_AMOUNT,
            cmpt.COMPONENT_TOTAL_AMOUNT_UNIT,
            ord.mrn,
            ord.ORDER_DOSE,
            ord.ORDER_DOSE_UNIT,
            ord.ORDERED_FREQUENCY,
            ord.ORDERED_ROUTE,
            ord.PRIMARY_DX,
            ord.DISPENSING_PHARMACY,
            ord.ordering_provider_id,
            ord.ORDER_INSTANT

        FROM TAB.Med_Orders_Clarity ord
        LEFT JOIN (
            SELECT DISTINCT
                ORDER_MED_ID,
                COMPONENT_MEDICATION_ID,
                COMPONENT_TOTAL_AMOUNT,
                COMPONENT_TOTAL_AMOUNT_UNIT
            FROM TAB.Workload_Dispense_Components_Clarity
            WHERE COMPONENT_INGREDIENT_TYPE = 'Medications'
            ) cmpt
            ON cmpt.ORDER_MED_ID = ord.ORDER_ID
        WHERE
            (ord.DISPENSING_PHARMACY LIKE 'UM CC%'
            OR ord.DISPENSING_PHARMACY LIKE 'UM CW 7%')
            and ord.ORDER_START_DTTM > '{START_DATE}'
    '''

q_concentration = '''
    SELECT DISTINCT
        inf.medication_id,
        inf.med_concentration,
        inf.med_concentration_unit,
        inf.med_strength,
        inf.med_strength_unit,
        inf.med_volume,
        inf.med_volume_unit
    FROM PharmDW.MART.med_info__erx_joined_rxnorm inf
    WHERE inf.med_concentration is not null
    '''

q_mar = f'''
    select
        mar.MAR_ACTION,
        mar.MAR_ORIG_DUE_TM,
        mar.ORDER_MED_ID
    from TAB.MAR_Clarity mar
    where mar.MAR_ORIG_DUE_TM >= '{START_DATE}'
    and mar.DISP_PHARMACY_ID in {pharm_ids}
    '''

q_rxcui = '''
    select
    inf.medication_id,
    ner_rxcui
    from PharmDW.MART.med_info__erx_joined_rxnorm inf
    '''

q_epic_ndc = '''
            SELECT DISTINCT
                                    p.medication_id,
                                    p.disp_product                       AS component_medication_id,
                                    p.scd_rxcui                         AS scd,
                                    p.scdc_rxcui                        AS scdc,
                                    p.ndc_rxcui                         AS ndc_rxcui
            FROM PharmDW.MART.med_info__erx_joined_rxnorm p
            WHERE
                (p.medication_id is not null or p.disp_product is not null)
'''

#---------------------------Functions------------------------------


#------------------Fetch Data--------------------
def get_engine():
    params = urllib.parse.quote_plus(DB_CONN_STR)
    return create_engine(f"mssql+pyodbc:///?odbc_connect={params}")

def sql_to_pkl (q:str,engine,filename:str):
    #Runs an sql query, cleans columns, and saves to pkl
    print(f"fetching {filename} data")
    df = pd.read_sql(q,engine)
    df = clean_cols(df)
    df_name = filename+'_df.pkl'
    save(df,name=df_name)
    return df

def refresh_data(engine):
    #Get dispense records
    disp_df = sql_to_pkl(q_disp,engine,'disp')
    #Get generics (disp2 table)
    disp2_df = sql_to_pkl(q_disp2,engine,'disp2')
    #Get medication orders
    ord_df = sql_to_pkl(q_orders,engine,'ord')
    #Get concentrations
    concentration_df = sql_to_pkl(q_concentration,engine,'concentration')
    #Get MAR records
    mar_df = sql_to_pkl(q_mar,engine,'mar')
    #Get rxcui's
    rxcui_df = sql_to_pkl(q_rxcui,engine,'rxcui')
    #Get ndcs
    epic_ndc_df = sql_to_pkl(q_epic_ndc,engine,'epic_ndc')

    return disp_df, disp2_df, ord_df, concentration_df, mar_df,rxcui_df, epic_ndc_df

#------------------Load Saved Data---------------
def load_from_pkl():
    disp_df = pd.read_pickle('data/disp_df.pkl')
    disp2_df = pd.read_pickle('data/disp2_df.pkl')
    ord_df = pd.read_pickle('data/ord_df.pkl')
    concentration_df = pd.read_pickle('data/concentration_df.pkl')
    mar_df = pd.read_pickle('data/mar_df.pkl')
    rxcui_df = pd.read_pickle('data/rxcui_df.pkl')
    epic_ndc_df = pd.read_pickle('data/epic_ndc_df.pkl')
    return disp_df, disp2_df, ord_df,concentration_df, mar_df,rxcui_df, epic_ndc_df

#------------------Merge Data--------------------
def merge_data():
    #Load saved data
    disp_df, disp2_df, ord_df,concentration_df, mar_df,rxcui_df, epic_ndc_df = load_from_pkl()
    #First align merge column dtypes
    for df, cols in [(disp_df, ['order_med_id']),
                    (disp2_df, ['order_med_id']),
                    (ord_df, ['order_id', 'medication_id','component_medication_id']),
                    (mar_df, ['order_med_id']),
                    (rxcui_df, ['ner_rxcui','medication_id']),
                    (concentration_df,['medication_id']),
                    (epic_ndc_df,['component_medication_id','medication_id'])]:
        for col in cols:
            df[col] = pd.to_numeric(df[col], errors='coerce').astype('Int64')
    print('Merging...')
    merged = pd.merge(disp2_df, disp_df, how='right')
    merged = pd.merge(merged, ord_df, left_on='order_med_id',
                      right_on='order_id', how='inner') #inner merge bc orders/dispenses may be available for different date ranges
    merged = pd.merge(merged, mar_df,how='left')
    merged = pd.merge(merged,concentration_df,how='left')
    merged = pd.merge(merged,
                  rxcui_df.rename(columns={'medication_id': 'component_medication_id'}),
                  on='component_medication_id', how='left')
    merged['component_medication_id'] = merged['component_medication_id'].fillna(merged['medication_id'])

    #ndc_df: try first on component, then on med id. Fill na from first with second.
    ##set up intermediate dataframes by dropping col not needed for merge
    ## agg last to drop duplicates and keep approx. most recent entry
    ndc_df_component = epic_ndc_df.drop(columns='medication_id').groupby('component_medication_id').agg('last')
    ndc_df_med = epic_ndc_df.drop(columns='component_medication_id').groupby('medication_id').agg('last')
    fallback = pd.merge(merged,ndc_df_med,left_on='component_medication_id', right_on='medication_id',how='left', validate='many_to_one')
    merged = pd.merge(merged, ndc_df_component, on='component_medication_id', how='left', validate='many_to_one')
    fill_cols = ['scd','scdc','ndc_rxcui']
    merged[fill_cols] = merged[fill_cols].fillna(fallback[fill_cols])

    save(merged,'disp_ord_mar_raw_df.pkl')
    return merged

#------------------Clean Data--------------------

def clean_cols(df):
    df.columns = [c.replace(' ', '_').lower() for c in df.columns]
    return df

def save(df, name):
    path = 'data/'+name
    df.to_pickle(path)
    print(f'  {name}: {len(df):,} rows')

def clean_id(val):
    try:
        result = str(int(float(val)))
    except (TypeError, ValueError, OverflowError):
        result = np.nan
    return result

def on_ma_list(df):
    'Adds bool feature: on current make-ahead list?'
    pattern = '|'.join(re.escape(x) for x in ma_list)
    df['on_ma_list'] =  df['major_generic_name'].str.contains(pattern,case=False,na=False)
    return df


def standardize_units(df:pd.DataFrame,
                      col_dose:str,
                      col_dose_units:str,):
    df[col_dose_units] = df[col_dose_units].str.lower()
    fill_mask = df[col_dose_units].isin(unit_factor_map.keys())
    df.loc[fill_mask,col_dose] = (df.loc[fill_mask,col_dose_units].map(unit_factor_map)
                                                    *df.loc[fill_mask,col_dose])
    fill_mask = df[col_dose_units].isin(unit_map.keys())
    df.loc[fill_mask,col_dose_units] = df.loc[fill_mask,col_dose_units].str.lower().map(unit_map)
    return df

def ml_to_dose(mar_df):
    '''Converts mg/ml dose units to mg'''
    #start with cleaned strings for dose unit and concentration unit
    unit = mar_df.component_total_amount_unit.str.lower().str.replace(' ', '')
    conc_unit = mar_df.med_concentration_unit.str.lower().str.replace(' ', '')
    #find rows with ml and dose unit can be mapped by standardize_units
    ##mask developed with Claude Opus 5.5 medium effort
    dose_unit = conc_unit.str.removesuffix('/ml')
    mask = ((unit == 'ml')
        & conc_unit.str.endswith('/ml', na=False)
        & dose_unit.isin(unit_map)
        & mar_df.med_concentration.notna())

    mar_df.loc[mask, 'component_total_amount'] *= mar_df.loc[mask, 'med_concentration']
    #Extract dose unit from concentration
    mar_df.loc[mask, 'component_total_amount_unit'] = dose_unit
    return mar_df


def clean_data():
    mar_df = pd.read_pickle('data/disp_ord_mar_raw_df.pkl')

    #Create label for med given
    mar_df['given'] = mar_df['mar_action'].notna()
    mar_df['not_given'] = 1- mar_df['given']

    #Remove PRN orders
    mar_df = mar_df.loc[~mar_df['ordered_frequency'].str.upper().str.contains('PRN')]

    #add quarter feature, map sites
    mar_df['quarter'] = mar_df.disp_due_dttm.dt.to_period('Q').dt.to_timestamp()
    mar_df['site'] = mar_df.dispensing_pharmacy.map(sites_disprx)

    #Fill missing components/units from dispense qty/units
    mar_df['component_medication_id'] = mar_df['component_medication_id'].fillna(mar_df['medication_id'])
    mar_df['component_total_amount'] = mar_df.component_total_amount.fillna(mar_df.dispensed_qty)
    mar_df['component_total_amount_unit'] = mar_df.component_total_amount_unit.fillna(mar_df.dispensed_unit)

    #Set datetime dtypes
    dt_cols = ['dispdatetime', 'disp_due_dttm', 'mar_orig_due_tm']
    mar_df[dt_cols] = mar_df[dt_cols].apply(pd.to_datetime, errors='coerce')
    clean = mar_df

    #Apply helper functions
    clean = ml_to_dose(clean)
    clean = standardize_units(clean,'component_total_amount','component_total_amount_unit')
    clean = on_ma_list(clean)
    id_cols =  ['order_med_id', 'order_id', 'mrn',
           'medication_id', 'component_medication_id', 'ordering_provider_id',
           'ner_rxcui', 'scd', 'scdc', 'ndc_rxcui']
    clean[id_cols] = clean[id_cols].map(clean_id)
    save(clean,'disp_ord_mar_df.pkl')
    return clean

#---------------------------Main-------------------------------------------
def main():
    #--------Connect to DB------------
    engine = get_engine()

    #--------Query data--------
    refresh_data(engine)

    #--------Merge dataframes------------
    merge_data()

    #--------Clean merged df---------------
    clean = clean_data()

    return clean


if __name__ == '__main__':
    main()
