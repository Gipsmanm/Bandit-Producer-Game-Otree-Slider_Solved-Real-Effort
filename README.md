One Bandit or Several?
Fragmented Predation and the Power to Choose Whom to Pay

This repository contains the experimental materials, data and analysis code for the paper.
Reproduce the results
Use Python 3.11. Place run_all.py and Bandit_Producer_Data_Book.xlsx in the same directory.

Install the Python dependencies listed at the beginning of run_all.py, then run
python run_all.py
This creates Paper.xlsx with the tables and figures for the paper and appendix.

For additional analyses and robustness checks, run
python run_all.py --extra
This creates Additional.xlsx.
Run the experiment locally
The experiment is implemented in oTree. From the repository root, install the experimental dependencies and start the development server
python -m pip install -r requirements.txt
otree devserver
Open http://localhost:8000. Session configurations are defined in settings.py.

The development server is intended for local testing. Running a live study requires a production deployment.
Repository contents
- Bandit_Producer_Data_Book.xlsx — processed participant and group data, with definitions in the Guide sheet.
- run_all.py — statistical analysis and figure generation.
- settings.py — oTree session configurations.
- session_* — experimental treatments.
- intro* — introductory modules.
- sliders/ — real-effort task.
- utils/, _static/, _templates/ — supporting components.
