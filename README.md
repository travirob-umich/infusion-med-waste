# infusion-med-waste
Visualization and prediction of medication waste for an outpatient infusion center

## Prerequisites: 
Python 3.9+
Packages: 
```
altair
ipykernel
joblib
matplotlib
numpy
pandas
private.py (DB_CONN_STR, pharm_ids, sites_accounts)
pyodbc
Python 3.13
requests
scikit-learn
shap
sqlalchemy
xgboost
```

## Assets
```
Database access (Michigan Medicine Pharmady Data Warehouse)
Internet access to rxnav.nlm.nih.gov
Microsoft ODBC Driver for SQL Server
```
## Project Structure
```
medication waste/
├──data/                      #output directory CSV files retrieved via SQL, intermediate, and cleaned dataframes
├──figures/                   #output directory for figures
├──models/                    #output for pickle files of trained models
├──refresh_data.py            #Python script: data loading and intiial cleaning
├──invoice.py                 #Python script: data cleaing
├──visual_exploration.ipynb   #Notebook 1: Descriptive analysis and visualization
├──classification.ipynb       #Notebook2: Predction of waste and evaluation
└── README.md
```

## Pipeline
**1. refresh_data.py**
Run this first. Runs required SQL queries, performs data cleaning/merging steps, and saves as local csv.

**2. invoice.py**
Run this second. Performs additional cleaning on invoice dataset.

**3. visual_exploration.ipynb**
Run this after 1 and 2. Contains figures and descriptive analysis of medication use and waste trends.

**4. classification.ipynb**
Run this after 1 and 2. Contains classification pipeline and evaluation metrics.
