# infusion-med-waste

This project combines dispense, order, medication administration record (MAR), and invoice data to visualizae and predict  medication waste for outpatient infusion centers.



## Prerequisites: 

### Access

- Michigan Medicine Pharmacy Data Warehouse (PharmDW)
- [Microsoft ODBC Driver for SQL Server]
- Internet access to `api.fda.gov` (package descriptions) and `rxnav.nlm.nih.gov` (RxNorm lookups)

### Python

Python 3.12 or later, with these packages:

Packages: 
```
pip install altair ipykernel joblib matplotlib numpy pandas pyodbc requests scikit-learn shap sqlalchemy tqdm vl-convert-python xgboost
```

## Project Structure
```
medication waste/
├──data/                      #output directory raw, intermediate, and cleaned data (not in respository)
├──figures/                   #output directory for figures
├──models/                    #output for pickle files of trained models
├── private.py                #connection settings and identifiers (not in repository)
├──refresh_data.py            #Python script: data loading and intiial cleaning
├──invoice.py                 #Python script: data cleaing
├──visual_exploration.ipynb   #Notebook 1: Descriptive analysis and visualization
├──classification.ipynb       #Notebook2: Predction of waste and evaluation
└── README.md
```

## Pipeline
**1. refresh_data.py**
Run this first. Runs required SQL queries for clinical data, performs data cleaning/merging steps, and saves as local pickle.

**2. invoice.py**
Run this second. Runs required SQL query for invoices. Performs additional cleaning on invoice dataset and fetches package descriptions form FDA API.

**4. rxnav.py**
Run this third. Fetches RxNav data for medications in both clinical and invoice data and saves a lookup table. 

**3. visual_exploration.ipynb**
Run this after 1 and 2. Contains figures and descriptive analysis of medication use and waste trends.

**4. classification.ipynb**
Run this after 1 and 2. Contains classification pipeline and evaluation metrics.
