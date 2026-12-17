# check-layer0.R -- prove that R reads what Python wrote (phase-0-spec.md section 5).
# Run from the solo-selenium folder:  Rscript tests/r/check-layer0.R <rows> <sumPageCount>
# The two numbers come from:  uv run --locked python -m solo_selenium layer0-counts
# Reads data/layer0/files with arrow and with duckdb and compares both with Python's figures.
args <- commandArgs(trailingOnly = TRUE)
expectedRows <- suppressWarnings(as.numeric(args[1]))
expectedPages <- suppressWarnings(as.numeric(args[2]))
if (length(args) != 2 || is.na(expectedRows) || is.na(expectedPages)) {
  cat("Usage: Rscript tests/r/check-layer0.R <rows> <sumPageCount>\n")
  quit(status = 2)
}
tableDir <- file.path("data", "layer0", "files", "v1")
parts <- list.files(tableDir, pattern = "^part-[0-9]+\\.parquet$", recursive = TRUE, full.names = TRUE)
if (length(parts) == 0) {
  cat("No parts found under", tableDir, "- run launchers\\run-layer0.bat first.\n")
  quit(status = 2)
}

arrowRows <- 0
arrowPages <- 0
for (part in parts) {
  column <- as.data.frame(arrow::read_parquet(part, col_select = "pageCount"))
  arrowRows <- arrowRows + nrow(column)
  arrowPages <- arrowPages + sum(as.numeric(column$pageCount), na.rm = TRUE)
}

# shared_home = FALSE keeps duckdb from creating a shared folder in the home directory (duckdb 2.x).
driver <- tryCatch(duckdb::duckdb(shared_home = FALSE), error = function(e) duckdb::duckdb())
con <- DBI::dbConnect(driver)
pattern <- gsub("\\\\", "/", file.path(tableDir, "dataSet=*", "part-*.parquet"))
result <- DBI::dbGetQuery(con, sprintf(
  "select count(*) as fileRows, sum(pageCount) as pageSum, count(distinct dataSet) as dataSets from read_parquet('%s', hive_partitioning = true)",
  pattern))
DBI::dbDisconnect(con, shutdown = TRUE)
duckRows <- as.numeric(result$fileRows)
duckPages <- as.numeric(result$pageSum)

cat(R.version.string, "\n")
cat("arrow", as.character(utils::packageVersion("arrow")), " duckdb", as.character(utils::packageVersion("duckdb")), "\n\n")
cat(sprintf("%-10s %14s %16s\n", "", "rows", "sum(pageCount)"))
cat(sprintf("%-10s %14.0f %16.0f\n", "Python", expectedRows, expectedPages))
cat(sprintf("%-10s %14.0f %16.0f\n", "R arrow", arrowRows, arrowPages))
cat(sprintf("%-10s %14.0f %16.0f\n", "R duckdb", duckRows, duckPages))
cat(sprintf("Data sets seen through the folder names: %d\n\n", as.integer(result$dataSets)))
agree <- all(c(arrowRows, duckRows) == expectedRows) && all(c(arrowPages, duckPages) == expectedPages)
cat(if (agree) "PASS: R and Python agree.\n" else "FAIL: the counts differ.\n")
quit(status = if (agree) 0 else 1)
