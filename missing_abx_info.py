import os
import re
from datetime import datetime
from pathlib import Path
import pandas as pd
import oracledb
from config.constants import ACCOUNT
from src.secrets_agent import SecretsAgent

pattern = re.compile(r"-\s*(\d+)\s*-\s*(\w+)\s*\((\d{4}-\d{2}-\d{2})\)")

mfs = SecretsAgent(account=ACCOUNT.LIVE).get_oracle_creds()



def sql(df, chunk_size=500):
    """Count MFS_ARTICLE rows for each (mid, dtformat) pair in df."""
    pairs = list(df[["mid", "dtformat"]].itertuples(index=False, name=None))
    rows = []

    mfs_connection = oracledb.connect(
        user=mfs.user,
        password=mfs.pw,
        dsn=mfs.dsn
    )
    try:
        with mfs_connection.cursor() as cursor:
            for i in range(0, len(pairs), chunk_size):
                chunk = pairs[i:i + chunk_size]
                # Replaces the Access [no abx count] table with a bind-variable pair list
                # DTFORMAT is a DATE column, so convert the text dates explicitly
                placeholders = ", ".join(
                    f"(:{2 * j + 1}, TO_DATE(:{2 * j + 2}, 'DD-MON-YYYY', 'NLS_DATE_LANGUAGE=ENGLISH'))"
                    for j in range(len(chunk))
                )
                query = f"""
                    SELECT
                        a.MID,
                        a.DTFORMAT,
                        COUNT(a.AN) AS AN_COUNT
                    FROM MFS.ARTICLE a
                    WHERE (a.MID, a.DTFORMAT) IN ({placeholders})
                    GROUP BY
                        a.MID,
                        a.DTFORMAT
                """
                binds = [v for pair in chunk for v in pair]
                cursor.execute(query, binds)
                rows.extend(cursor.fetchall())
    finally:
        mfs_connection.close()

    out = pd.DataFrame(rows, columns=["mid", "dtformat", "an_count"])
    # DATE comes back as datetime; convert to the same DD-MON-YYYY text used in df
    out["dtformat"] = pd.to_datetime(out["dtformat"]).dt.strftime("%d-%b-%Y").str.upper()
    return out


def sql_details(pairs_df, chunk_size=500):
    """Article/issue details for each (mid, dtformat) pair in pairs_df."""
    columns = ["AN", "MID", "DTFORMAT", "PAGESIZE", "LIBFILE", "OFFSET",
               "DTISSPRF", "FILEINDX"]
    pairs = list(pairs_df[["mid", "dtformat"]].itertuples(index=False, name=None))
    rows = []
    if not pairs:
        return pd.DataFrame(columns=columns)

    mfs_connection = oracledb.connect(
        user=mfs.user,
        password=mfs.pw,
        dsn=mfs.dsn
    )
    try:
        with mfs_connection.cursor() as cursor:
            for i in range(0, len(pairs), chunk_size):
                chunk = pairs[i:i + chunk_size]
                placeholders = ", ".join(
                    f"(:{2 * j + 1}, TO_DATE(:{2 * j + 2}, 'DD-MON-YYYY', 'NLS_DATE_LANGUAGE=ENGLISH'))"
                    for j in range(len(chunk))
                )
                query = f"""
                    SELECT
                        a.AN,
                        a.MID,
                        a.DTFORMAT,
                        a.PAGESIZE,
                        a.LIBFILE,
                        a."OFFSET",
                        i.DTISSPRF,
                        i.FILEINDX
                    FROM MFS.ARTICLE a
                    INNER JOIN MFS.ISSUE i
                        ON i.MID = a.MID
                        AND i.DTFORMAT = a.DTFORMAT
                    WHERE (a.MID, a.DTFORMAT) IN ({placeholders})
                """
                binds = [v for pair in chunk for v in pair]
                cursor.execute(query, binds)
                rows.extend(cursor.fetchall())
    finally:
        mfs_connection.close()

    out = pd.DataFrame(rows, columns=columns)
    # Whole numbers where present; missing values stay missing (nullable Int64)
    out["OFFSET"] = pd.to_numeric(out["OFFSET"], errors="coerce").astype("Int64")
    out["DTFORMAT"] = pd.to_datetime(out["DTFORMAT"]).dt.strftime("%d-%b-%Y").str.upper()
    return out


def read_pasted_text():
    print("Paste the text below, then press Enter on a blank line to finish:")
    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if not line.strip():
            if lines:
                break
            continue  # ignore leading blank lines
        lines.append(line)
    return "\n".join(lines)


RED = "\033[91m"
BLUE = "\033[94m"
RESET = "\033[0m"


def rainbow(text):
    """Color each character of text through the rainbow (ANSI 256-color)."""
    palette = [196, 208, 226, 46, 51, 21, 129]  # red, orange, yellow, green, cyan, blue, purple
    out, i = [], 0
    for ch in text:
        if ch.isspace():
            out.append(ch)
        else:
            out.append(f"\033[38;5;{palette[i % len(palette)]}m{ch}")
            i += 1
    return "".join(out) + RESET


def table_text(df, row_colors=None):
    """df as text; if row_colors is given, wrap each data row in its ANSI color."""
    lines = df.to_string(index=False).split("\n")
    if row_colors is None:
        return "\n".join(lines)
    header, rows = lines[0], lines[1:]
    colored = [f"{c}{line}{RESET}" if c else line for line, c in zip(rows, row_colors)]
    return "\n".join([header] + colored)


def build_report(result, details, color=False):
    bar = "=" * 70

    result_colors = details_colors = None
    if color:
        # percentage >= 50 -> red
        # of those, an_count <= 5 -> blue instead of red; other rows stay uncolored
        result_colors = [
            (BLUE if c <= 5 else RED) if pd.notna(p) and p >= 50 else None
            for p, c in zip(result["percentage"], result["an_count"])
        ]
        blue_pairs = {
            (m, d)
            for m, d, c in zip(result["mid"], result["dtformat"], result_colors)
            if c == BLUE
        }
        # PAGESIZE <= 20 -> red; pairs that were blue in result are blue instead
        # (blue only applies up to PAGESIZE 20 too); everything else uncolored
        sizes = pd.to_numeric(details["PAGESIZE"], errors="coerce")
        details_colors = [
            (BLUE if (m, d) in blue_pairs else RED) if v <= 20 else None
            for m, d, v in zip(details["MID"], details["DTFORMAT"], sizes)
        ]

    return (
        f"{bar}\nRESULT (an_count_no_abx vs an_count)\n{bar}\n"
        f"{table_text(result, result_colors)}\n\n"
        f"{bar}\nDETAILS (pairs with percentage >= 50)\n{bar}\n"
        + (table_text(details, details_colors) if not details.empty else "(none)")
        + "\n"
    )


def save_report(report):
    now = datetime.now()
    logs_dir = Path(__file__).resolve().parent / "logs_missing_abx"
    logs_dir.mkdir(exist_ok=True)
    out_file = logs_dir / f"{now:%Y-%m-%d}.txt"
    # Append so a second run on the same day does not overwrite the first
    with open(out_file, "a", encoding="utf-8") as f:
        f.write(f"Run at {now:%Y-%m-%d %H:%M:%S}\n{report}\n")
    return out_file


def save_excel(result, details, txt_file):
    """Write result/details to an .xlsx beside the log, same base name.

    A second run on the same day replaces the workbook with the latest run
    (the .txt log keeps every run).
    """
    xlsx_file = Path(txt_file).with_suffix(".xlsx")
    with pd.ExcelWriter(xlsx_file, engine="openpyxl") as writer:
        for name, frame in (("Percentage", result), ("Details", details)):
            frame.to_excel(writer, sheet_name=name, index=False)
            ws = writer.sheets[name]
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for col in ws.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(width + 2, 40)
    return xlsx_file


def main():
    text = read_pasted_text()
    matches = pattern.findall(text)
    if not matches:
        print("No matching lines found.")
        return

    df = pd.DataFrame(matches, columns=["an", "mid", "dtformat"])
    df["dtformat"] = pd.to_datetime(df["dtformat"]).dt.strftime("%d-%b-%Y").str.upper()

    counts = (
        df.groupby(["mid", "dtformat"])["an"]
        .nunique()
        .reset_index(name="an_count_no_abx")
    )
    db_counts = sql(counts)
    result = counts.merge(db_counts, on=["mid", "dtformat"], how="left")
    result["an_count"] = result["an_count"].fillna(0).astype(int)
    result["percentage"] = (
        result["an_count_no_abx"] / result["an_count"].where(result["an_count"] != 0) * 100
    ).round(2)
    result = result[["mid", "dtformat", "an_count_no_abx", "an_count", "percentage"]]
    result = result.sort_values("percentage", ascending=True, na_position="last").reset_index(drop=True)


    high = result[result["percentage"] >= 50]
    details = sql_details(high)
    # PAGESIZE comes back as text, so sort on its numeric value (display is unchanged)
    details = details.sort_values(
        "PAGESIZE",
        key=lambda s: pd.to_numeric(s, errors="coerce"),
        ascending=True,
        na_position="last",
    ).reset_index(drop=True)

    report = build_report(result, details)  # plain text, saved to file
    os.system("")  # turns on ANSI color support in the Windows console
    print()
    print(build_report(result, details, color=True))  # colored, window only
    out_file = save_report(report)
    print(f"\nSaved to: {out_file}")
    print(f"Excel saved to: {save_excel(result, details, out_file)}")
    print()
    #REMOVE BELOW PRINT STATEMENT ON PAIN OF DEATH
    print("NO MORE MICROSOFT ACCESS DARN IT")

    return df, result, details


if __name__ == "__main__":
    main()
