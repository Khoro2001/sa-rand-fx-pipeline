"""Generate the Power BI Project (PBIP) for the Rand Exchange-Rate Pipeline report.

Report-as-code: this script writes the semantic model (TMDL) and the report
(PBIR JSON) so the whole Power BI report lives in Git as readable text.

"""
from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

NAME = "RandFXPipeline"
ROOT = Path(__file__).resolve().parent
REPORT = ROOT / f"{NAME}.Report"
MODEL = ROOT / f"{NAME}.SemanticModel"
RAW = "https://raw.githubusercontent.com/Khoro2001/sa-rand-fx-pipeline/main/data/"
S = "https://developer.microsoft.com/json-schemas/fabric"
NS = uuid.UUID("5e1f0a22-7c3b-4d8e-9f10-a2b3c4d5e6f7")


def gid(*parts: str) -> str:
    """Stable GUID so regenerating the project produces no noise in Git diffs."""
    return str(uuid.uuid5(NS, "/".join(parts)))


def write(path: Path, content) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(content, str):
        content = json.dumps(content, indent=2, ensure_ascii=False)
    path.write_text(content + "\n", encoding="utf-8", newline="\n")


# ---------------------------------------------------------------------------
# Semantic model (TMDL)
# ---------------------------------------------------------------------------
TABLES = {
    "dim_currency": [("currency", "string"), ("currency_name", "string"), ("country_or_region", "string"),
                     ("region", "string"), ("in_basket", "boolean"), ("why_it_matters", "string")],
    "fx_daily": [("rate_date", "dateTime"), ("currency", "string"), ("zar_per_unit", "double"), ("pct_change_1d", "double"),
                 ("ma_50", "double"), ("ma_200", "double"), ("volatility_30d_pct", "double")],
    "fx_monthly": [("currency", "string"), ("month", "dateTime"), ("avg_rate", "double"), ("open_rate", "double"),
                   ("close_rate", "double"), ("high_rate", "double"), ("low_rate", "double"), ("trading_days", "int64"),
                   ("pct_change_mom", "double")],
    "fx_latest": [("currency", "string"), ("currency_name", "string"), ("rate_date", "dateTime"), ("zar_per_unit", "double"),
                  ("pct_change_1d", "double"), ("pct_change_1m", "double"), ("pct_change_ytd", "double"),
                  ("pct_change_1y", "double"), ("high_52w", "double"), ("low_52w", "double"), ("volatility_30d_pct", "double")],
    "fx_basket": [("rate_date", "dateTime"), ("basket_index", "double")],
    "dq_results": [("check", "string"), ("severity", "string"), ("passed", "boolean"), ("failing_rows", "int64"),
                   ("detail", "string"), ("run_id", "string")],
    "pipeline_runs": [("run_id", "string"), ("started_at_utc", "string"), ("finished_at_utc", "string"), ("duration_s", "double"),
                      ("status", "string"), ("extract_from", "dateTime"), ("rows_extracted", "int64"), ("rows_inserted", "int64"),
                      ("rows_updated", "int64"), ("rows_unchanged", "int64"), ("total_rows", "int64"),
                      ("latest_rate_date", "dateTime"), ("checks_passed", "int64"), ("checks_total", "int64"),
                      ("warnings", "int64"), ("error", "string")],
}
PATHS = {t: f"gold/{t}.csv" for t in ("dim_currency", "fx_daily", "fx_monthly", "fx_latest", "fx_basket")} | {
    "dq_results": "quality/dq_results.csv", "pipeline_runs": "logs/pipeline_runs.csv"}
M_TYPES = {"string": "type text", "int64": "Int64.Type", "double": "type number", "dateTime": "type date",
           "boolean": "type logical"}
FORMATS = {"zar_per_unit": "0.0000", "ma_50": "0.0000", "ma_200": "0.0000", "avg_rate": "0.0000", "open_rate": "0.0000",
           "close_rate": "0.0000", "high_rate": "0.0000", "low_rate": "0.0000", "high_52w": "0.0000", "low_52w": "0.0000",
           "rate_date": "yyyy-mm-dd", "month": "yyyy-mm", "total_rows": "#,0"}
SORT_BY = {}
DIM, DAILY, MON, LAT, BSK, DQ, RUNS = ("dim_currency", "fx_daily", "fx_monthly", "fx_latest", "fx_basket",
                                       "dq_results", "pipeline_runs")


def latest_of(cur):
    return f'CALCULATE ( MAX ( fx_latest[zar_per_unit] ), fx_latest[currency] = "{cur}" )'


MEASURES = {
    DAILY: [
        ("Rate", "AVERAGE ( fx_daily[zar_per_unit] )", "0.0000"),
        ("50-day Average", "AVERAGE ( fx_daily[ma_50] )", "0.0000"),
        ("200-day Average", "AVERAGE ( fx_daily[ma_200] )", "0.0000"),
        ("Volatility 30d", "AVERAGE ( fx_daily[volatility_30d_pct] )", "0.0"),
        ("Latest Rate", "VAR d = MAX ( fx_daily[rate_date] ) RETURN CALCULATE ( [Rate], fx_daily[rate_date] = d )", "0.0000"),
    ],
    LAT: [
        ("USD ZAR", latest_of("USD"), "0.00"),
        ("EUR ZAR", latest_of("EUR"), "0.00"),
        ("GBP ZAR", latest_of("GBP"), "0.00"),
        ("CNY ZAR", latest_of("CNY"), "0.000"),
        ("YTD Change", "AVERAGE ( fx_latest[pct_change_ytd] )", "0.0"),
        ("YTD Bar Colour", 'IF ( [YTD Change] > 0, "#D64545", "#2E9E5B" )', None),
    ],
    BSK: [
        ("Basket Index", "AVERAGE ( fx_basket[basket_index] )", "0.0"),
        ("Basket Index Latest", "VAR d = MAX ( fx_basket[rate_date] ) RETURN CALCULATE ( [Basket Index], fx_basket[rate_date] = d )", "0.0"),
    ],
    DQ: [
        ("Checks Passed", "CALCULATE ( COUNTROWS ( dq_results ), dq_results[passed] = TRUE () )", "0"),
        ("Checks Total", "COUNTROWS ( dq_results )", "0"),
        ("Check Colour", 'IF ( SELECTEDVALUE ( dq_results[passed] ), "#E3F4EA", IF ( SELECTEDVALUE ( dq_results[severity] ) = "error", "#FBE4E4", "#FDF1D8" ) )', None),
    ],
    RUNS: [
        ("Runs", "COUNTROWS ( pipeline_runs )", "0"),
        ("Success Rate", 'DIVIDE ( CALCULATE ( COUNTROWS ( pipeline_runs ), pipeline_runs[status] = "success" ), [Runs] )', "0%"),
        ("Rows in Silver", "VAR r = MAX ( pipeline_runs[finished_at_utc] ) RETURN CALCULATE ( MAX ( pipeline_runs[total_rows] ), pipeline_runs[finished_at_utc] = r )", "#,0"),
    ],
}
RELATIONSHIPS = [(DAILY, "currency", DIM, "currency"), (MON, "currency", DIM, "currency"), (LAT, "currency", DIM, "currency")]


def q(name: str) -> str:
    return f"'{name}'" if any(c in name for c in " %()-") else name


def table_tmdl(table: str, cols: list[tuple[str, str]]) -> str:
    t = "\t"
    out = [f"table {table}", f"{t}lineageTag: {gid(table)}", ""]
    for mname, expr, fmt in MEASURES.get(table, []):
        out.append(f"{t}measure {q(mname)} = {expr}")
        if fmt:
            out.append(f"{t*2}formatString: {fmt}")
        out.append(f"{t*2}lineageTag: {gid(table, 'm', mname)}")
        out.append("")
    for col, dtype in cols:
        out.append(f"{t}column {col}")
        out.append(f"{t*2}dataType: {dtype}")
        if col in FORMATS:
            out.append(f"{t*2}formatString: {FORMATS[col]}")
        out.append(f"{t*2}lineageTag: {gid(table, col)}")
        out.append(f"{t*2}summarizeBy: none")
        out.append(f"{t*2}sourceColumn: {col}")
        if (table, col) in SORT_BY:
            out.append(f"{t*2}sortByColumn: {SORT_BY[(table, col)]}")
        out.append("")
        out.append(f"{t*2}annotation SummarizationSetBy = User")
        out.append("")
    names = ", ".join(f'"{c}"' for c, _ in cols)
    types = ", ".join(f'{{"{c}", {M_TYPES[d]}}}' for c, d in cols)
    m = [
        "let",
        f'    Source = Csv.Document(Web.Contents("{RAW}{PATHS[table]}"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
        "    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
        f"    Selected = Table.SelectColumns(Promoted, {{{names}}}, MissingField.UseNull),",
        "    Blanks = Table.ReplaceValue(Selected, \"\", null, Replacer.ReplaceValue, Table.ColumnNames(Selected)),",
        f'    Typed = Table.TransformColumnTypes(Blanks, {{{types}}}, "en-US")',
        "in",
        "    Typed",
    ]
    out.append(f"{t}partition {table} = m")
    out.append(f"{t*2}mode: import")
    out.append(f"{t*2}source =")
    out.extend(f"{t*4}{line}" for line in m)
    out.append("")
    return "\n".join(out)


def build_model() -> None:
    write(MODEL / "definition.pbism", {
        "$schema": f"{S}/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.0", "settings": {}})
    write(MODEL / ".platform", {
        "$schema": f"{S}/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "SemanticModel", "displayName": NAME},
        "config": {"version": "2.0", "logicalId": gid("model")}})
    d = MODEL / "definition"
    write(d / "database.tmdl", "database\n\tcompatibilityLevel: 1567\n")
    refs = "\n".join(f"ref table {t}" for t in TABLES)
    write(d / "model.tmdl",
          "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
          "\tsourceQueryCulture: en-US\n\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n"
          "annotation PBI_QueryOrder = " + json.dumps(list(TABLES)) + "\n\n"
          f"{refs}\n")
    for table, cols in TABLES.items():
        write(d / "tables" / f"{table}.tmdl", table_tmdl(table, cols))
    rels = [f"relationship {gid('rel', f, fc)}\n\tfromColumn: {f}.{fc}\n\ttoColumn: {t}.{tc}\n"
            for f, fc, t, tc in RELATIONSHIPS]
    write(d / "relationships.tmdl", "\n".join(rels))


# ---------------------------------------------------------------------------
# Report (PBIR)
# ---------------------------------------------------------------------------
def lit(v) -> dict:
    if isinstance(v, bool):
        s = "true" if v else "false"
    elif isinstance(v, (int, float)):
        s = f"{v}D"
    else:
        s = "'" + str(v).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": s}}}


def col(table: str, column: str) -> dict:
    return {"field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}},
            "queryRef": f"{table}.{column}", "nativeQueryRef": column}


def measure(table: str, name: str) -> dict:
    return {"field": {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}},
            "queryRef": f"{table}.{name}", "nativeQueryRef": name}


def title(text: str) -> dict:
    return {"title": [{"properties": {"show": lit(True), "text": lit(text)}}]}


def visual(name, vtype, x, y, w, h, roles: dict, heading=None, objects=None, z=0):
    v = {"visualType": vtype,
         "query": {"queryState": {role: {"projections": projs} for role, projs in roles.items()}},
         "drillFilterOtherVisuals": True}
    if objects:
        v["objects"] = objects
    if heading:
        v["visualContainerObjects"] = title(heading)
    return name, {
        "$schema": f"{S}/item/report/definition/visualContainer/1.0.0/schema.json",
        "name": name,
        "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z},
        "visual": v,
    }


def slicer(name, x, y, w, h, table, column, heading):
    return visual(name, "slicer", x, y, w, h, {"Values": [col(table, column)]}, heading,
                  objects={"data": [{"properties": {"mode": lit("Dropdown")}}]})


def card(name, x, y, w, h, table, m, heading):
    return visual(name, "card", x, y, w, h, {"Values": [measure(table, m)]}, heading)


def colour_rule(table, colour_measure, prop="fill", obj="dataPoint", metadata=None):
    sel = {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}
    if metadata:
        sel["metadata"] = metadata
    return {obj: [{"properties": {prop: {"solid": {"color": {"expr": {"Measure": {
        "Expression": {"SourceRef": {"Entity": table}}, "Property": colour_measure}}}}}}, "selector": sel}]}


def cur_slicer(name):
    return slicer(name, 20, 16, 260, 64, DIM, "currency_name", "Currency")


PAGES = {
    "overview": ("Overview", [
        cur_slicer("slicerCurrency"),
        card("cardUsd", 296, 16, 185, 64, LAT, "USD ZAR", "Rand per US$"),
        card("cardEur", 489, 16, 185, 64, LAT, "EUR ZAR", "Rand per euro"),
        card("cardGbp", 682, 16, 185, 64, LAT, "GBP ZAR", "Rand per pound"),
        card("cardCny", 875, 16, 185, 64, LAT, "CNY ZAR", "Rand per yuan"),
        card("cardBasket", 1068, 16, 192, 64, BSK, "Basket Index Latest", "Rand basket index"),
        visual("lineRate", "lineChart", 20, 96, 1240, 330,
               {"Category": [col(DAILY, "rate_date")], "Y": [measure(DAILY, m) for m in ("Rate", "50-day Average", "200-day Average")]},
               "Rand per unit of the selected currency, with 50- and 200-day averages (higher = weaker rand)"),
        visual("barYtd", "clusteredBarChart", 20, 442, 1240, 258,
               {"Category": [col(LAT, "currency")], "Y": [measure(LAT, "YTD Change")]},
               "Change this year in the rand price of each currency (%): red = rand weaker, green = rand stronger",
               objects=colour_rule(LAT, "YTD Bar Colour")),
    ]),
    "risk": ("Volatility", [
        cur_slicer("slicerCurrencyRisk"),
        visual("lineVol", "lineChart", 20, 96, 1240, 300,
               {"Category": [col(DAILY, "rate_date")], "Y": [measure(DAILY, "Volatility 30d")]},
               "Annualised 30-day volatility of daily moves (%)"),
        visual("tableMonthly", "tableEx", 20, 412, 1240, 288, {"Values": [
            col(MON, "currency"), col(MON, "month"), col(MON, "avg_rate"), col(MON, "high_rate"), col(MON, "low_rate"),
            col(MON, "close_rate"), col(MON, "pct_change_mom")]}, "Monthly summary"),
    ]),
    "basket": ("Basket index", [
        visual("lineBasket", "lineChart", 20, 20, 1240, 680,
               {"Category": [col(BSK, "rate_date")], "Y": [measure(BSK, "Basket Index")]},
               "Rand basket index: equal-weighted USD, EUR, GBP, CNY and JPY (100 = first day of the series; higher = weaker rand)"),
    ]),
    "health": ("Pipeline health", [
        card("cardPassed", 20, 16, 300, 64, DQ, "Checks Passed", "Quality checks passed (latest run)"),
        card("cardTotal", 336, 16, 300, 64, DQ, "Checks Total", "Quality checks run"),
        card("cardSuccess", 652, 16, 300, 64, RUNS, "Success Rate", "Pipeline run success rate"),
        card("cardRows", 968, 16, 292, 64, RUNS, "Rows in Silver", "Rows in the silver layer"),
        visual("tableChecks", "tableEx", 20, 96, 1240, 300, {"Values": [
            col(DQ, "check"), col(DQ, "severity"), col(DQ, "passed"), col(DQ, "failing_rows"), col(DQ, "detail")]},
            "Data-quality checks from the latest run",
            objects=colour_rule(DQ, "Check Colour", prop="backColor", obj="values", metadata=f"{DQ}.detail")),
        visual("tableRuns", "tableEx", 20, 412, 1240, 288, {"Values": [
            col(RUNS, "started_at_utc"), col(RUNS, "status"), col(RUNS, "rows_extracted"), col(RUNS, "rows_inserted"),
            col(RUNS, "rows_updated"), col(RUNS, "total_rows"), col(RUNS, "duration_s")]}, "Pipeline run log"),
    ]),
}


def build_report() -> None:
    write(REPORT / "definition.pbir", {
        "$schema": f"{S}/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    write(REPORT / ".platform", {
        "$schema": f"{S}/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "Report", "displayName": NAME},
        "config": {"version": "2.0", "logicalId": gid("report")}})
    d = REPORT / "definition"
    write(d / "version.json", {"$schema": f"{S}/item/report/definition/versionMetadata/1.0.0/schema.json",
                               "version": "2.0.0"})
    theme = json.loads((ROOT / "theme.json").read_text())
    write(REPORT / "StaticResources" / "RegisteredResources" / "RandFXPipeline.json", theme)
    write(REPORT / "StaticResources" / "SharedResources" / "BaseThemes" / "CY24SU10.json",
          {"name": "CY24SU10", "dataColors": theme["dataColors"], "foreground": "#252423",
           "background": "#FFFFFF", "tableAccent": theme["tableAccent"]})
    write(d / "report.json", {
        "$schema": f"{S}/item/report/definition/report/1.0.0/schema.json",
        "themeCollection": {
            "baseTheme": {"name": "CY24SU10", "reportVersionAtImport": "5.61", "type": "SharedResources"},
            "customTheme": {"name": "RandFXPipeline.json", "reportVersionAtImport": "5.61",
                            "type": "RegisteredResources"}},
        "layoutOptimization": "None",
        "resourcePackages": [
            {"name": "SharedResources", "type": "SharedResources",
             "items": [{"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": "BaseTheme"}]},
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": "RandFXPipeline.json", "path": "RandFXPipeline.json", "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized",
                     "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                     "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True},
    })
    write(d / "pages" / "pages.json", {"$schema": f"{S}/item/report/definition/pagesMetadata/1.0.0/schema.json",
                                       "pageOrder": list(PAGES), "activePageName": "overview"})
    for page, (display, visuals) in PAGES.items():
        write(d / "pages" / page / "page.json", {
            "$schema": f"{S}/item/report/definition/page/1.0.0/schema.json",
            "name": page, "displayName": display, "displayOption": "FitToPage", "height": 720, "width": 1280})
        for i, (vname, body) in enumerate(visuals):
            body["position"]["z"] = i * 1000
            body["position"]["tabOrder"] = i * 1000
            write(d / "pages" / page / "visuals" / vname / "visual.json", body)


def main() -> None:
    for folder in (REPORT, MODEL):
        if folder.exists():
            shutil.rmtree(folder)
    build_model()
    build_report()
    write(ROOT / f"{NAME}.pbip", {
        "$schema": f"{S}/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0",
        "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True}})
    write(ROOT / ".gitignore", "**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
    print("Power BI project written to", ROOT / f"{NAME}.pbip")


if __name__ == "__main__":
    main()
