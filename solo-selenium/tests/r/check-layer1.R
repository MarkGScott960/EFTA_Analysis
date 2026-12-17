# check-layer1.R -- prove that R reads what Python wrote for layer 1.
# Run from the solo-selenium folder:
#   Rscript tests/r/check-layer1.R <pageRows> <sumPageWidth> <wordRows> <sumWordX0>
# The four numbers come from:  uv run --locked python -m solo_selenium layer1-counts
# Reads data/layer1/pages and data/layer1/words (text source dojLayer) with arrow and with duckdb
# and compares both with Python's figures. Only numbers are read; no text column is loaded.
args <- commandArgs(trailingOnly = TRUE)
expected <- suppressWarnings(as.numeric(args))
if (length(args) != 4 || any(is.na(expected))) {
  cat("Usage: Rscript tests/r/check-layer1.R <pageRows> <sumPageWidth> <wordRows> <sumWordX0>\n")
  quit(status = 2)
}
tables <- list(
  list(name = "pages", dir = file.path("data", "layer1", "pages", "v1"), column = "pageWidth"),
  list(name = "words", dir = file.path("data", "layer1", "words", "v1", "textSource=dojLayer"), column = "x0"))

# shared_home = FALSE keeps duckdb from creating a shared folder in the home directory (duckdb 2.x).
driver <- tryCatch(duckdb::duckdb(shared_home = FALSE), error = function(e) duckdb::duckdb())
con <- DBI::dbConnect(driver)
found <- c()
for (item in tables) {
  parts <- list.files(item$dir, pattern = "^part-[0-9]+\\.parquet$", recursive = TRUE, full.names = TRUE)
  if (length(parts) == 0) {
    cat("No parts found under", item$dir, "- run launchers\\run-layer1.bat first.\n")
    quit(status = 2)
  }
  arrowRows <- 0
  arrowSum <- 0
  for (part in parts) {
    column <- as.data.frame(arrow::read_parquet(part, col_select = tidyselect::all_of(item$column)))
    arrowRows <- arrowRows + nrow(column)
    arrowSum <- arrowSum + sum(as.numeric(column[[item$column]]), na.rm = TRUE)
  }
  pattern <- gsub("\\\\", "/", file.path(item$dir, "dataSet=*", "part-*.parquet"))
  result <- DBI::dbGetQuery(con, sprintf(
    "select count(*) as n, coalesce(sum(cast(%s as bigint)), 0) as total from read_parquet('%s', hive_partitioning = true)",
    item$column, pattern))
  found <- c(found, arrowRows, arrowSum, as.numeric(result$n), as.numeric(result$total))
}
DBI::dbDisconnect(con, shutdown = TRUE)

cat(R.version.string, "\n")
cat("arrow", as.character(utils::packageVersion("arrow")), " duckdb", as.character(utils::packageVersion("duckdb")), "\n\n")
cat(sprintf("%-10s %14s %20s %16s %22s\n", "", "pages rows", "sum(pageWidth)", "words rows", "sum(words.x0)"))
cat(sprintf("%-10s %14.0f %20.0f %16.0f %22.0f\n", "Python", expected[1], expected[2], expected[3], expected[4]))
cat(sprintf("%-10s %14.0f %20.0f %16.0f %22.0f\n", "R arrow", found[1], found[2], found[5], found[6]))
cat(sprintf("%-10s %14.0f %20.0f %16.0f %22.0f\n", "R duckdb", found[3], found[4], found[7], found[8]))
agree <- all(c(found[1], found[3]) == expected[1]) && all(c(found[2], found[4]) == expected[2]) &&
  all(c(found[5], found[7]) == expected[3]) && all(c(found[6], found[8]) == expected[4])
cat(if (agree) "\nPASS: R and Python agree.\n" else "\nFAIL: the counts differ.\n")
quit(status = if (agree) 0 else 1)
