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
Microsoft ODBC Driver for SQL Server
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

#Assets
```
Database access (Michigan Medicine Pharmady Data Warehouse)
Internet access to rxnav.nlm.nih.gov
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
