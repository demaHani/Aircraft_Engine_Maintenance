# Makes the reports folder a package: PDF report generation lives in pdf_builder.py.
# It only formats the data it is given; services/report_service.py collects that data.

# (Without this file, `from ..reports.pdf_builder import ...` from other folders would not find the module.)
