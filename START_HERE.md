# Start here: put GymIQ on your GitHub

The finished project is the folder named **gym-equipment-optimizer**. Its files belong at the top level of your new repository. Keep this separate from MarginIQ.

## 1. Download and open the project

Download the ZIP and double-click it to extract the folder. Move the extracted `gym-equipment-optimizer` folder somewhere you want to keep it, such as Documents. Open that folder in VS Code.

In VS Code, choose **Terminal → New Terminal**. The terminal should open inside the project folder. If using the Mac Terminal app instead, type `cd `, drag the project folder into the terminal window, and press Return.

Check your Python version:

```bash
python3 --version
```

Use Python 3.11 or 3.12 for the tested setup. If you need Python, use the official [Python downloads](https://www.python.org/downloads/) page.

## 2. Run the local dashboard

Enter these commands from the project folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-core.txt
python app.py
```

Open [http://127.0.0.1:8501](http://127.0.0.1:8501) in your browser. You should see GymIQ with the illustrative strength-focused scenario. Keep the terminal open while using it. Press Control+C in the terminal to stop it.

On later visits, activate the environment and run `python app.py` again; you do not need to recreate the environment.

The inputs are intentionally editable. Try selecting the balanced or cardio-focused profile, changing the budget, or changing the minimum coverage floor. Click **Optimize equipment mix** after changes. Labels make it clear when displayed results are stale.

## 3. Create a new empty GitHub repository

Open [the new repository form](https://github.com/new?owner=1thomasb1&name=gym-equipment-optimizer&description=GymIQ%3A%20an%20explainable%20gym%20equipment%20mix%20optimizer%20with%20budget%2C%20space%2C%20and%20demand%20constraints&visibility=public).

Use:

| Field | Value |
|---|---|
| Owner | `1thomasb1` |
| Repository name | `gym-equipment-optimizer` |
| Description | `GymIQ: an explainable gym equipment mix optimizer with budget, space, and demand constraints` |
| Visibility | Public, for a public portfolio |
| Add README / license / .gitignore | Leave unselected; these files are already supplied |

Click **Create repository**. [GitHub's repository instructions](https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-new-repository) explain why an existing project should start with an empty remote repository.

## 4. Upload all project files

In a terminal inside the project folder, run:

```bash
git init -b main
git add .
git commit -m "Build GymIQ gym equipment optimizer"
git remote add origin https://github.com/1thomasb1/gym-equipment-optimizer.git
git push -u origin main
```

Use the same GitHub sign-in method you used for MarginIQ. If Git asks for credentials, sign in through VS Code, GitHub Desktop, or `gh auth login` if the GitHub CLI is installed. Do not paste a password or access token into the source code.

If a command says that a remote already exists or histories conflict, stop and check the exact repository instead of force-pushing. A fresh extracted project and a new empty remote should not need a force push.

Refresh the repository page. You should see `README.md`, `app.py`, `streamlit_app.py`, `gymiq`, `data`, `docs`, `tests`, and `web` at the repository root. The `README` displays the model description and its example chart. GitHub's **Actions** tab shows the automated checks once they run.

The ZIP includes the GitHub workflow, theme configuration, and ignore rules. Using `git add .` includes the needed configuration while excluding `.venv` and generated scratch exports.

## 5. Deploy the Streamlit version

Use the same [Streamlit Community Cloud](https://share.streamlit.io/) account as MarginIQ. This project has a separate Streamlit entrypoint that calls the same optimizer.

Choose **Create app**, then enter:

| Setting | Value |
|---|---|
| Repository | `1thomasb1/gym-equipment-optimizer` |
| Branch | `main` |
| Main file path | `streamlit_app.py` |
| Python version | 3.12 |

Select **Deploy**. The root `requirements.txt` installs Streamlit and the core dependencies automatically. Do not use `app.py` as the Community Cloud entrypoint; that file runs the separate local HTTP dashboard.

The Streamlit interface has the same core optimizer, editable assumptions, baseline comparison, demand uploads, Census option, and exports. The custom local dashboard also contains budget sensitivity. The interfaces have different layouts.

If you want to check Streamlit locally first, stop the local server and run:

```bash
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

Follow the official [Streamlit deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy) if the service's labels change.

## 6. Add the live link once it exists

After deployment succeeds, copy the actual app URL and add a line near the top of `README.md`:

```markdown
[Run the live GymIQ app](PASTE_YOUR_ACTUAL_STREAMLIT_URL_HERE)
```

Replace the entire placeholder before committing. The project intentionally has no fabricated live-app URL or CI-success badge.

You can then pin the repository on your GitHub profile alongside MarginIQ.

## 7. Make the project yours

Before discussing the work in interviews, run the app, change a few assumptions, and review [the methodology](docs/METHODOLOGY.md). Be ready to explain the difference between arrivals and occupancy, per-visitor demand and session length, aggregate coverage and minimum service, and a synthetic demonstration and measured business impact.

A useful next improvement is to replace the synthetic profile with a small, anonymous real-gym observation study. Keep the raw-data provenance and the validation results with the project.
