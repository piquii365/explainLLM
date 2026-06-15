## ExplainLLM

Run the Streamlit UI:

```bash
streamlit run gui.py
```

The app reuses the HTML templates in `app/` and can generate the same validation and debugging reports as the CLI entry point in `main.py`.

On first run, the project also creates `explainllm.db` from `schema.sql` and stores validation/debugging runs there so the generated reports and analysis traces are available locally.
