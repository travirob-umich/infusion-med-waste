"""Refresh the dispense / order / MAR extracts from PharmDW.

Writes to the same folder as this script:
    disp_df.csv, disp2_df.csv, ord_df.csv, mar_df.csv, disp_ord_mar_df.csv

dispenses_mar.ipynb then loads disp_ord_mar_df.csv under "Clean Data".
"""

#---------------------Import statements---------------------------
import urllib.parse
from pathlib import Path

import pandas as pd
import numpy as np
from sqlalchemy import create_engine

from private import DB_CONN_STR, sites_accounts, pharm_ids

#------------------------Objects------------------------------------
OUT_DIR = Path(__file__).resolve().parent / 'data'

START_DATE = '2025-01-01'

#Friendly pharmacy  names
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
            #non coverted
            'mEq': 'mEq',
            'mL': 'mL',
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

q_pharm_ids = '''
            select distinct
                disp.PHARMACY_ID
            from TAB.Workload_Dispenses_Clarity disp
            where (disp.PHARMACY_NAME like 'UM CC%'
                or  disp.PHARMACY_NAME like 'UM CW 7%')
            '''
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
            '''

q_orders =  '''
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
            and ord.ORDER_START_DTTM > '2025-01-01'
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

q_invoices =  '''
    select
        inv.invoice_date,
        inv.invoice_number,
        inv.ship_quantity,
        inv.ndc_upc_number_raw,
        inv.account_type,
        inv.rx_description,
        inv.ship_to_name,
        inv.customer_star_account_number,
        inv.monetary_amount,
        inv.unit_price,
        inv.unit_or_basis_of_measurement_code,
        inv.rxcui,
        inv.ner_rxcui,
        inv.ndc_rxcui
    from 
        PharmDW.MART.finance__abc_invoices_joined_rxnorm inv
    where
    inv.customer_star_account_number in ('049432890',
     '049431881',
     '100586825',
     '100586816',
     '100586764',
     '100586769',
     '049379309',
     '049379596',
     '049437569',
     '049437528',
     '010560914',
     '010560431')
    '''

q_epic_ndc = 'select * from CR.Med_ERx_to_NDC_Clarity ndc'

#---------------------------Functions------------------------------


#------------------Fetch Data--------------------
def get_engine():
    params = urllib.parse.quote_plus(DB_CONN_STR)
    return create_engine(f"mssql+pyodbc:///?odbc_connect={params}")

def sql_to_csv (q:str,engine,filename:str):
    #Runs an sql query, cleans columns, and saves to CSV
    print(f"fetching {filename} data")
    df = pd.read_sql(q,engine)
    df = clean_cols(df)
    df_name = filename+'_df.csv'
    save(df,name=f'{OUT_DIR}/{df_name}')
    return df

def refresh_data(engine):
    #Get dispense records
    disp_df = sql_to_csv(q_disp,engine,'disp')
    #Get generics (disp2 table)
    disp2_df = sql_to_csv(q_disp2,engine,'disp2')
    #Get medication orders
    ord_df = sql_to_csv(q_orders,engine,'ord')
    #Get concentrations
    concentration_df = sql_to_csv(q_concentration,engine,'concentration')
    #Get MAR records
    mar_df = sql_to_csv(q_mar,engine,'mar')
    #Get rxcui's
    rxcui_df = sql_to_csv(q_rxcui,engine,'rxcui')
    #Get ndcs
    epic_ndc_df = sql_to_csv(q_epic_ndc,engine,'epic_ndc')
    epic_ndc_df = epic_ndc_df.groupby(by='medication_id',as_index=False).agg('last')
    save(epic_ndc_df,'epic_ndc_df.csv')
    #Get_invoices
    invoice_df = sql_to_csv(q_invoices,engine,'invoice')

    return disp_df, disp2_df, ord_df, concentration_df, mar_df,rxcui_df, epic_ndc_df, invoice_df

#------------------Load Saved Data---------------
def load_from_csv():
    disp_df = pd.read_csv(f'{OUT_DIR}/disp_df.csv',low_memory=False)
    disp2_df = pd.read_csv(f'{OUT_DIR}/disp2_df.csv',low_memory=False)
    ord_df = pd.read_csv(f'{OUT_DIR}/ord_df.csv',low_memory=False)
    concentration_df = pd.read_csv(f'{OUT_DIR}/concentration_df.csv',low_memory=False)
    mar_df = pd.read_csv(f'{OUT_DIR}/mar_df.csv',low_memory=False)
    rxcui_df = pd.read_csv(f'{OUT_DIR}/rxcui_df.csv',low_memory=False)
    epic_ndc_df = pd.read_csv(f'{OUT_DIR}/epic_ndc_df.csv',low_memory=False)
    return disp_df, disp2_df, ord_df,concentration_df, mar_df,rxcui_df, epic_ndc_df

#------------------Merge Data--------------------
def merge_data():
    #Load saved data
    disp_df, disp2_df, ord_df,concentration_df, mar_df,rxcui_df, epic_ndc_df = load_from_csv()
    #First align merge column dtypes
    for df, cols in [(disp_df, ['order_med_id']),
                    (disp2_df, ['order_med_id']),
                    (ord_df, ['order_id', 'medication_id','component_medication_id']),
                    (mar_df, ['order_med_id']),
                    (rxcui_df, ['ner_rxcui','medication_id']),
                    (concentration_df,['medication_id']),
                    (epic_ndc_df,['medication_id'])]:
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
    merged = pd.merge(merged,epic_ndc_df,on='medication_id',how='left',validate=
                      'many_to_one')

    save(merged,'disp_ord_mar_raw_df.csv')
    return merged

#------------------Clean Data--------------------

def clean_cols(df):
    df.columns = [c.replace(' ', '_').lower() for c in df.columns]
    return df

def save(df, name):
    path = OUT_DIR / name
    df.to_csv(path, index=False)
    print(f'  {name}: {len(df):,} rows')

def clean_mar_df(mar_df:pd.DataFrame):
    mar_df = mar_df.copy()
    #Create label for med given
    mar_df['given'] = mar_df['mar_action'].notna()
    mar_df['not_given'] = 1- mar_df['given']

    #Remove PRN orders
    mar_df = mar_df.loc[~mar_df['ordered_frequency'].str.upper().str.contains('PRN')]

    #add month feature, map sites
    mar_df['quarter'] = mar_df.disp_due_dttm.dt.to_period('Q').dt.to_timestamp()
    mar_df['site'] = mar_df.dispensing_pharmacy.map(sites_disprx)

    #Fill missing components/units from dispense qty/units
    mar_df['component_medication_id'] = mar_df['component_medication_id'].fillna(mar_df['medication_id'])
    mar_df['component_total_amount'] = mar_df.component_total_amount.fillna(mar_df.dispensed_qty)
    mar_df['component_total_amount_unit'] = mar_df.component_total_amount_unit.fillna(mar_df.dispensed_unit)
    return mar_df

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

def concentration_to_dose(mar_df):
    #Find rows where amount is ML
    ml_mask = mar_df.component_total_amount_unit.str.lower().str.replace(' ','')=='ml'
    #Get cocentration units
    conc_list = mar_df.loc[ml_mask,'med_concentration_unit'].dropna().unique().tolist()
    for conc_unit in conc_list:
        per_ml_mask = mar_df.med_concentration_unit.str.lower().str.replace(' ','')==conc_unit
        to_mg_mask = per_ml_mask & ml_mask
        #Calculate amount in MG; update units label 
        mar_df.loc[to_mg_mask,'component_total_amount'] = (mar_df.loc[to_mg_mask,'component_total_amount']
                                                        * mar_df.loc[to_mg_mask,'med_concentration'])
        mar_df.loc[to_mg_mask,'component_total_amount_unit'] = 'mg'
    return mar_df

def concentration_to_dose(mar_df):
    #Find rows where amount is ML
    ml_mask = mar_df.component_total_amount_unit.str.lower().str.replace(' ','')=='ml'
    #Get cocentration units
    conc_list = mar_df.loc[ml_mask,'med_concentration_unit'].dropna().unique().tolist()
    #TODO: get concentration unit from concentration unit
    for conc_unit in conc_list:
        per_ml_mask = mar_df.med_concentration_unit.str.lower().str.replace(' ','')==conc_unit
        to_mg_mask = per_ml_mask & ml_mask
        #Calculate amount in MG; update units label 
        mar_df.loc[to_mg_mask,'component_total_amount'] = (mar_df.loc[to_mg_mask,'component_total_amount']
                                                        * mar_df.loc[to_mg_mask,'med_concentration'])
        mar_df.loc[to_mg_mask,'component_total_amount_unit'] = 'mg'
    return mar_df

def clean_data():
    merged = pd.read_csv(f'{OUT_DIR}/disp_ord_mar_raw_df.csv',
                         parse_dates=['dispdatetime', 'disp_due_dttm', 'mar_orig_due_tm'],
                         low_memory=False)
    clean = clean_mar_df(merged)
    clean = concentration_to_dose(clean)
    clean = standardize_units(clean,'component_total_amount','component_total_amount_unit')
    save(clean,'disp_ord_mar_df.csv')
    return clean

#---------------------------Main-------------------------------------------
def main(refresh_pharm_ids = False):
    #--------Connect to DB------------
    engine = get_engine()
    #Get pharmacy ids
    if refresh_pharm_ids:
        print('refreshing pharmacy ids')
        pharm_ids = pd.read_sql(q_pharm_ids,engine)
        pharm_ids = pharm_ids['PHARMACY_ID'].astype('int64').tolist()
        pharm_ids = '(' + ','.join(str(i) for i in pharm_ids) + ')'
    
    #--------Query data--------
    refresh_data(engine)

    #--------Merge dataframes------------
    merge_data()

    #--------Clean merged df---------------
    clean = clean_data()

    return clean


if __name__ == '__main__':
    main()
