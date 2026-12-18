# Codebook

Generated from the files in `schemas/` by `python -m solo_selenium codebook`. Do not edit by hand; change the schema file and regenerate.

How to read it:

- Kind: `stored` is read directly from the source, `derived` is computed by pinned code, `predicted` is a model or heuristic output.
- Tier: the lowest release tier that may contain the column. Tier 1 is the working tier (Mark only), tier 2 the research tier, tier 3 the public tier. A tier 3 column may appear in every tier; a tier 1 column never leaves the working tier.
- Every table is partitioned by `dataSet`, which is stored in the folder name, not inside the Parquet files. Tables that can hold more than one text source add a `textSource` folder above it.
- Positions and sizes on a page are whole numbers in hundredths of a PDF point (7,200 is one inch), on the page as displayed, measured from its top left corner. Whole numbers keep the tables identical across operating systems.
- An empty cell in the data (null) means the value is absent, not applicable, or could not be determined; each definition says which.

## files

- Layer: 0
- Schema version: 1
- Primary key: `dataSet`, `fileId`
- One row per file in the manifest, including excluded files. The frozen input list.

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Folder of the DOJ release the file was downloaded into, for example Data_Set_09. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. Unique among included files; 271 numbers appear in two folders, so the key is dataSet plus fileId. |
| `fileName` | string | stored | 3 (public) | File name as downloaded, for example EFTA00048963.pdf. |
| `eftaStart` | int64 | derived | 3 (public) | EFTA number of the first page. Equal to fileId. |
| `eftaEnd` | int64 | derived | 3 (public) | EFTA number of the last page (eftaStart plus pageCount minus 1). Null when the page count is unknown or zero. |
| `pageCount` | int32 | stored | 3 (public) | Number of pages, as counted when the manifest was built. Null for files that are not PDFs. |
| `sizeBytes` | int64 | stored | 3 (public) | File size in bytes. |
| `sha256` | string | stored | 3 (public) | SHA-256 of the file's bytes, lowercase hex. |
| `isPdf` | bool | stored | 3 (public) | True when the file begins with the PDF signature. Decided by signature, not by name or size. |
| `included` | bool | derived | 3 (public) | True when the file is part of the corpus that later layers process. False rows are kept so every manifest file is accounted for. |
| `excludeReason` | string | derived | 3 (public) | Why an excluded file is excluded: testCopy (in an excluded test folder), notPdf, zeroPages, unreadablePdf, crossSetDuplicate (same number and same content as a kept copy in another set), misfiledConflict (same number as a kept copy in another set but different content), unresolvedDuplicate. Null for included files. |
| `duplicateOf` | string | derived | 3 (public) | For a crossSetDuplicate row, the dataSet of the kept copy with the same fileId and the same sha256. Null otherwise. |
| `prevFileId` | int64 | derived | 3 (public) | fileId of the nearest included file with a lower number in the same set. Null when there is none. |
| `nextFileId` | int64 | derived | 3 (public) | fileId of the nearest included file with a higher number in the same set. Null when there is none. |
| `gapBefore` | int64 | derived | 3 (public) | Numbers missing between the last page of the preceding file in the same folder and this file's first page, counting every file in the folder whether included or not; 0 when the numbers are continuous or overlap. Null for the first file of a folder, for files in excluded test folders, and when the preceding file's page count is unknown or zero. Includes jumps that the gaps table classifies as numbering artifacts. |
| `overlapsNext` | bool | derived | 3 (public) | True when the file has more pages than the distance to the next file number in the same folder. Null when the file's page count is unknown or zero and for files in excluded test folders. |
| `publicStatus` | string | derived | 3 (public) | Whether the file is on the live DOJ site as of the check date: public, absent, or changed. Null until the withdrawn-file check has run; results are written as a new table version, not as an edit. |
| `publicStatusCheckedOn` | date32 | derived | 3 (public) | Date of the check behind publicStatus. Null until the withdrawn-file check has run. |

## gaps

- Layer: 0
- Schema version: 1
- Primary key: `dataSet`, `afterFileId`, `kind`
- One row per break in page numbering. Continuity is checked over every file of a folder except excluded test folders, in EFTA order.

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file named by afterFileId. |
| `afterFileId` | int64 | derived | 3 (public) | fileId of the file after which the break occurs. For betweenSets rows, the included file holding the set's last included page. |
| `eftaFrom` | int64 | derived | 3 (public) | First EFTA number of the break. For gap, numberingArtifact, and betweenSets rows, the first number with no page; for the two overlap kinds, the first number claimed by two files. |
| `eftaTo` | int64 | derived | 3 (public) | Last EFTA number of the break, inclusive. |
| `pagesMissing` | int64 | derived | 3 (public) | Count of numbers from eftaFrom to eftaTo for gap, numberingArtifact, and betweenSets rows; 0 for the two overlap kinds. |
| `kind` | string | derived | 3 (public) | gap: numbers missing inside a set. numberingArtifact: a jump that is not missing pages, either because one side is a file excluded as crossSetDuplicate or misfiledConflict or because config.yaml lists it. overlap: a file has more pages than the distance to the next file number. consecutiveNumberOverlap: an overlap where the next file number is exactly one higher although the file has more than one page. betweenSets: numbers between the last included page of one set and the first included page of the next set. A gap means pages are absent from this copy; it does not say whether DOJ withheld them or the download missed them. |
| `kindReason` | string | derived | 3 (public) | Short reason for a numberingArtifact row. Null for other kinds. |

## publicStatus

- Layer: 0
- Schema version: 0
- Primary key: `dataSet`, `fileId`, `checkedOn`
- Status: draft. Version 0 is the schema of the 100-file withdrawn-file pilot (P0-11); the full check fixes version 1.
- One row per file per check of the live DOJ site. A status request only; no file is downloaded.

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set whose address on the DOJ site was asked for. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file asked for. Control rows ask for a number this copy does not hold. |
| `checkedOn` | date32 | stored | 3 (public) | Date of the request, UTC. |
| `sampleRole` | string | derived | 3 (public) | Why the file is in the pilot: probe (asked first), control (a number known to be missing here), special (excluded in layer 0, or one number in two sets), random. |
| `requestMethod` | string | stored | 3 (public) | HEAD, or GET with a one-byte range when the site refuses HEAD. |
| `httpStatus` | int32 | stored | 3 (public) | HTTP status code of the first response, before any redirect. Null when no response arrived. |
| `redirectKind` | string | derived | 3 (public) | none, ageVerify (redirect to the site's age-verification page), or other. |
| `contentType` | string | stored | 3 (public) | Content type the site reported, without parameters. Null when absent. |
| `reportedBytes` | int64 | stored | 3 (public) | File size the site reported. Null when absent. |
| `manifestBytes` | int64 | stored | 3 (public) | sizeBytes of this copy in layer 0. Null for control rows. |
| `publicStatus` | string | derived | 3 (public) | public (found as a PDF with the same size as this copy), changed (found as a PDF with a different size), absent (404 or 410), gated (redirected to age verification, so nothing is learned), unknown (anything else). |
| `responseSeconds` | float32 | stored | 3 (public) | Seconds from sending the request to receiving the response headers. |

## annotations

- Layer: 1
- Schema version: 1
- Primary key: `dataSet`, `fileId`, `pageNo`, `annotationNo`
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per annotation, form field, or link on a page. Expected to be empty for this release. Working tier as a whole until redaction boxes exist (phase-1-spec.md section 3).

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `pageNo` | int32 | derived | 3 (public) | Page number within the file, starting at 1. |
| `annotationNo` | int32 | derived | 3 (public) | Number on the page, from 1: annotations first, then form fields, then links. |
| `kind` | string | stored | 3 (public) | Annotation type as the PDF names it (for example Highlight or Square), widget for a form field, or link. |
| `x0` | int32 | stored | 3 (public) | Left edge of the annotation's box, in hundredths of a PDF point on the page as displayed, measured from the top left corner. |
| `y0` | int32 | stored | 3 (public) | Top edge of the annotation's box, in the same units. |
| `x1` | int32 | stored | 3 (public) | Right edge of the annotation's box, in the same units. |
| `y1` | int32 | stored | 3 (public) | Bottom edge of the annotation's box, in the same units. |

## chars

- Layer: 1
- Schema version: 1
- Primary key: `dataSet`, `fileId`, `pageNo`, `textSource`, `blockNo`, `lineNo`, `spanNo`, `charNo`
- Folders: `textSource`, `dataSet` (outermost first; stored in folder names, not inside the Parquet files)
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per character per text source, with its box and starting point: the finest level the text layer offers. Empty when config layer1.storeChars is false. Working tier as a whole until redaction boxes exist (phase-1-spec.md section 3).

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `pageNo` | int32 | derived | 3 (public) | Page number within the file, starting at 1. |
| `textSource` | string | stored | 3 (public) | Where the text came from, as registered in reference/text-sources.csv. dojLayer is the text layer in the PDF as DOJ released it; other values name an OCR engine. Stored in the folder name. |
| `blockNo` | int32 | stored | 1 (working) | Text block number on the page. |
| `lineNo` | int32 | stored | 1 (working) | Line number within the block. |
| `spanNo` | int32 | stored | 1 (working) | Run number within the line. |
| `charNo` | int32 | stored | 1 (working) | Character number within the run, from 0. |
| `c` | string | stored | 1 (working) | The character, unchanged. White space is kept. |
| `x0` | int32 | stored | 1 (working) | Left edge of the character's box, in hundredths of a PDF point on the page as displayed, measured from the top left corner. |
| `y0` | int32 | stored | 1 (working) | Top edge of the character's box, in the same units. |
| `x1` | int32 | stored | 1 (working) | Right edge of the character's box, in the same units. |
| `y1` | int32 | stored | 1 (working) | Bottom edge of the character's box, in the same units. |
| `originX` | int32 | stored | 1 (working) | Horizontal position of the character's starting point on the baseline, in hundredths of a PDF point on the page as displayed, measured from the top left corner. |
| `originY` | int32 | stored | 1 (working) | Vertical position of that starting point, in the same units. |
| `isSynthetic` | bool | stored | 1 (working) | The reader added the character itself (usually a space between words that the PDF does not store). Null when the reader gives no such flag. |

## drawingItems

- Layer: 1
- Schema version: 1
- Primary key: `dataSet`, `fileId`, `pageNo`, `drawingNo`, `itemNo`
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per segment of a vector drawing, with its points, so any path can be redrawn exactly. Working tier as a whole until redaction boxes exist (phase-1-spec.md section 3).

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `pageNo` | int32 | derived | 3 (public) | Page number within the file, starting at 1. |
| `drawingNo` | int32 | derived | 3 (public) | Number of the drawing on the page, as in drawings. |
| `itemNo` | int32 | derived | 3 (public) | Number of the segment within the drawing, from 1, in drawing order. |
| `kind` | string | stored | 3 (public) | re: a rectangle, given by two opposite corners (points 0 and 1). l: a line from point 0 to point 1. c: a curve from point 0 to point 3 with control points 1 and 2. qu: a four-sided shape with corners 0 to 3. |
| `orientation` | int32 | stored | 3 (public) | For a rectangle, the direction it was drawn in, as the reader reports it (1 or -1). Null for other kinds. |
| `x0` | int32 | stored | 3 (public) | Horizontal position of point 0, in hundredths of a PDF point on the page as displayed, measured from the top left corner. Null when the segment has no point 0. |
| `y0` | int32 | stored | 3 (public) | Vertical position of point 0, in the same units. Null when the segment has no point 0. |
| `x1` | int32 | stored | 3 (public) | Horizontal position of point 1, in the same units. Null when the segment has no point 1. |
| `y1` | int32 | stored | 3 (public) | Vertical position of point 1, in the same units. Null when the segment has no point 1. |
| `x2` | int32 | stored | 3 (public) | Horizontal position of point 2, in the same units. Null when the segment has no point 2. |
| `y2` | int32 | stored | 3 (public) | Vertical position of point 2, in the same units. Null when the segment has no point 2. |
| `x3` | int32 | stored | 3 (public) | Horizontal position of point 3, in the same units. Null when the segment has no point 3. |
| `y3` | int32 | stored | 3 (public) | Vertical position of point 3, in the same units. Null when the segment has no point 3. |

## drawings

- Layer: 1
- Schema version: 1
- Primary key: `dataSet`, `fileId`, `pageNo`, `drawingNo`
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per vector drawing (path) on a page, as read. Whether a page's drawings are the standard background fill is judged in pageObjectMeasures. Working tier as a whole until redaction boxes exist (phase-1-spec.md section 3).

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `pageNo` | int32 | derived | 3 (public) | Page number within the file, starting at 1. |
| `drawingNo` | int32 | derived | 3 (public) | Number of the drawing on the page, from 1, in the order the reader lists them. |
| `seqNo` | int32 | stored | 3 (public) | Position of the drawing in the page's paint order (from 0); compare with pages.imagePaintSeq to see which is drawn first. Null when the reader gives none. |
| `pathType` | string | stored | 3 (public) | f for a filled path, s for a stroked path, fs for both. Null when the reader gives none. |
| `itemCount` | int32 | stored | 3 (public) | Number of segments in the path. |
| `itemKinds` | string | stored | 3 (public) | Kinds of the first 8 segments, joined by +: re is a rectangle, l a line, c a curve, qu a four-sided shape. Ends in +more when the path is longer. |
| `x0` | int32 | stored | 3 (public) | Left edge of the drawing's box, in hundredths of a PDF point on the page as displayed, measured from the top left corner. |
| `y0` | int32 | stored | 3 (public) | Top edge of the drawing's box, in the same units. |
| `x1` | int32 | stored | 3 (public) | Right edge of the drawing's box, in the same units. |
| `y1` | int32 | stored | 3 (public) | Bottom edge of the drawing's box, in the same units. |
| `fillLuminance` | int32 | stored | 3 (public) | Brightness of the fill color in thousandths: 0 is black, 1000 is white. Null when the path is not filled. |
| `fillOpacity` | int32 | stored | 3 (public) | Opacity of the fill in thousandths: 1000 is solid. Null when the path is not filled or the reader gives none. |
| `strokeLuminance` | int32 | stored | 3 (public) | Brightness of the stroke color in thousandths. Null when the path is not stroked. |
| `fillRgb` | int32 | stored | 3 (public) | Fill color as red, green, blue, each 0 to 255, packed as red * 65536 + green * 256 + blue. Null when the path is not filled. |
| `strokeRgb` | int32 | stored | 3 (public) | Stroke color, packed the same way. Null when the path is not stroked. |
| `strokeOpacity` | int32 | stored | 3 (public) | Opacity of the stroke in thousandths. Null when the reader gives none. |
| `lineWidth` | int32 | stored | 3 (public) | Stroke width in hundredths of a point. Null when the reader gives none. |
| `evenOdd` | bool | stored | 3 (public) | The fill uses the even-odd rule: where two shapes of the path overlap, the overlap is left unfilled. With a page-size rectangle and a smaller one inside it, that fills only the frame between them. Null when the reader gives none. |
| `closePath` | bool | stored | 3 (public) | The path is closed back to its start. Null when the reader gives none. |

## fileMetadata

- Layer: 1
- Schema version: 2
- Primary key: `dataSet`, `fileId`
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per PDF that the layer 1 read stage could open: what the file itself says, and whether the bytes read are the bytes in layer 0. Every readable file outside the test folders is read, included or not; join to files and filter on included. Working tier as a whole until redaction boxes exist (phase-1-spec.md section 3).

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `sha256Read` | string | stored | 3 (public) | SHA-256 of the file's bytes as read by this stage, lowercase hex. |
| `sha256Matches` | bool | derived | 3 (public) | sha256Read equals sha256 in layer 0. False means the file on disk is not the file the manifest describes. |
| `sizeBytesRead` | int64 | stored | 3 (public) | File size in bytes as read by this stage. |
| `sizeMatches` | bool | derived | 3 (public) | sizeBytesRead equals sizeBytes in layer 0. |
| `pageCountRead` | int32 | stored | 3 (public) | Number of pages the reader finds. Null when the file opens but its pages cannot be counted (for example it needs a password). |
| `pageCountMatchesManifest` | bool | derived | 3 (public) | pageCountRead equals pageCount in layer 0. Null when pageCountRead is null. The pages actually present are the ones read. |
| `eofMarkerCount` | int32 | stored | 3 (public) | Number of end-of-file markers (%%EOF) in the file's bytes. More than one usually means the file was saved again after it was first written. A marker that happens to occur inside compressed data is counted too; that is rare. |
| `eofOffsets` | string | stored | 3 (public) | Byte position of each end-of-file marker, in order, joined by commas. The gaps between them are the sizes of the file's successive saves. Cut after 50 markers. |
| `pdfVersion` | string | stored | 3 (public) | PDF format version as the reader reports it, for example PDF 1.7. Null when absent. |
| `producer` | string | stored | 3 (public) | Producer field of the document information, as stored. Null when absent or empty. |
| `creator` | string | stored | 3 (public) | Creator field of the document information, as stored. Null when absent or empty. |
| `title` | string | stored | 1 (working) | Title field, as stored. Null when absent or empty. Working tier because it can hold names. |
| `author` | string | stored | 1 (working) | Author field, as stored. Null when absent or empty. Working tier because it can hold names. |
| `subject` | string | stored | 1 (working) | Subject field, as stored. Null when absent or empty. Working tier. |
| `keywords` | string | stored | 1 (working) | Keywords field, as stored. Null when absent or empty. Working tier. |
| `creationDate` | string | stored | 3 (public) | Creation date field, as stored (a PDF date string, not parsed). Null when absent or empty. |
| `modDate` | string | stored | 3 (public) | Modification date field, as stored (not parsed). Null when absent or empty. |
| `isEncrypted` | bool | stored | 3 (public) | The file is encrypted. |
| `wasRepaired` | bool | stored | 3 (public) | The reader had to repair the file's structure to open it. |
| `trailerId0` | string | stored | 3 (public) | First half of the file identifier in the PDF trailer, lowercase hex. It is set when a file is first written. Null when absent or not in hex form. |
| `trailerId1` | string | stored | 3 (public) | Second half of the file identifier, lowercase hex. It changes when a file is saved again. Null when absent or not in hex form. |
| `xmpBytes` | int64 | stored | 3 (public) | Size in bytes of the XMP metadata packet; 0 when the file has none. Null when it could not be read. |
| `embeddedFileCount` | int32 | stored | 3 (public) | Number of files embedded in the PDF. Null when it could not be read. |
| `outlineCount` | int32 | stored | 3 (public) | Number of bookmark (outline) entries. Null when it could not be read. |
| `formFieldCount` | int32 | stored | 3 (public) | Number of form fields; 0 when the file is not a form. Null when it could not be read. |
| `xrefLength` | int32 | stored | 3 (public) | Number of entries in the file's object table, a rough measure of how many objects it holds. Null when it could not be read. |
| `isLinearized` | bool | stored | 3 (public) | The file is laid out for fast web viewing. Null when it could not be read. |
| `layerCount` | int32 | stored | 3 (public) | Number of layers (optional content groups) the file defines. Content on a layer can be shown or hidden. Null when it could not be read. |
| `layersOffCount` | int32 | stored | 3 (public) | Number of layers that are switched off when the file is opened. What is drawn on such a layer is not displayed, and is in no row of words, spans, chars, pageText, drawings, or imagePaints; it is still in pdfObjects. Null when it could not be read. |

## imagePaints

- Layer: 1
- Schema version: 1
- Primary key: `dataSet`, `fileId`, `pageNo`, `paintNo`
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per time an image is painted on a page, in paint order, with the box it fills. Which image object is painted is in the page's drawing instructions (pdfObjects). Working tier as a whole until redaction boxes exist (phase-1-spec.md section 3).

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `pageNo` | int32 | derived | 3 (public) | Page number within the file, starting at 1. |
| `paintNo` | int32 | derived | 3 (public) | Number of the image paint on the page, from 1, in paint order. |
| `seqNo` | int32 | stored | 3 (public) | Position in the page's paint order (from 0), on the same scale as drawings.seqNo. |
| `kind` | string | stored | 3 (public) | Paint operation as the reader names it: fill-image for a picture, fill-imgmask for a one-bit mask painted in a color. |
| `x0` | int32 | stored | 3 (public) | Left edge of the painted area, in hundredths of a PDF point on the page as displayed, measured from the top left corner. |
| `y0` | int32 | stored | 3 (public) | Top edge of the painted area, in the same units. |
| `x1` | int32 | stored | 3 (public) | Right edge of the painted area, in the same units. |
| `y1` | int32 | stored | 3 (public) | Bottom edge of the painted area, in the same units. |

## images

- Layer: 1
- Schema version: 1
- Primary key: `dataSet`, `fileId`, `pageNo`, `imageNo`
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per image object a page refers to. No image is decoded or stored. Where an image is painted is on pages (the largest image paint). Working tier as a whole until redaction boxes exist (phase-1-spec.md section 3).

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `pageNo` | int32 | derived | 3 (public) | Page number within the file, starting at 1. |
| `imageNo` | int32 | derived | 3 (public) | Number of the image on the page, from 1, in order of object number, then name. |
| `xref` | int32 | stored | 3 (public) | Object number of the image inside the PDF. |
| `name` | string | stored | 3 (public) | Name the page uses for the image. |
| `widthPx` | int32 | stored | 3 (public) | Image width in pixels. |
| `heightPx` | int32 | stored | 3 (public) | Image height in pixels. |
| `bitsPerComponent` | int32 | stored | 3 (public) | Bits per color component. |
| `colorSpace` | string | stored | 3 (public) | Color space as the PDF names it, for example DeviceGray or Indexed. Null when absent. |
| `encoding` | string | stored | 3 (public) | Compression filter of the stored image, for example FlateDecode. Null when none. |
| `hasMask` | bool | stored | 3 (public) | The image has a separate transparency mask. |
| `viaForm` | bool | stored | 3 (public) | The image is reached through a nested form object, not named by the page directly. |
| `storedBytes` | int64 | stored | 3 (public) | Size in bytes of the image as stored in the PDF (still compressed). |
| `sha256` | string | stored | 1 (working) | SHA-256 of the image bytes as stored in the PDF (still compressed, not decoded), lowercase hex. Two copies of the same picture compressed differently have different values. Working tier for now (decided 2026-12-17). |

## pageObjectMeasures

- Layer: 1
- Schema version: 1
- Primary key: `dataSet`, `fileId`, `pageNo`
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per page: judgments about the page's image and drawings, computed by the derive stage with the thresholds in config.yaml (layer1Derive). A page the reader failed on has nulls. Working tier as a whole until redaction boxes exist (phase-1-spec.md section 3).

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `pageNo` | int32 | derived | 3 (public) | Page number within the file, starting at 1. |
| `largestImageCoverage` | float32 | derived | 3 (public) | Area of the largest image paint over the page area; 0 when no image is painted. |
| `fullPageImage` | bool | derived | 3 (public) | largestImageCoverage is at least layer1Derive.fullPageImageMinCoverage (0.8). |
| `imageDpi` | float32 | derived | 3 (public) | Resolution of the page image: its pixel width over its painted width in inches. Null unless the page has exactly one image, painted once. |
| `drawingsAreStandard` | bool | derived | 3 (public) | The page has exactly one drawing, and it is a fill at least as bright as layer1Derive.lightFillMinLuminance that covers at least layer1Derive.standardDrawingMinAreaShare of the page. |

## pageText

- Layer: 1
- Schema version: 1
- Primary key: `dataSet`, `fileId`, `pageNo`, `textSource`
- Folders: `textSource`, `dataSet` (outermost first; stored in folder names, not inside the Parquet files)
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per page per text source: the page's text as the source gives it, so it never has to be rebuilt from words. Pages the reader failed on have no row. Working tier as a whole until redaction boxes exist (phase-1-spec.md section 3).

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `pageNo` | int32 | derived | 3 (public) | Page number within the file, starting at 1. |
| `textSource` | string | stored | 3 (public) | Where the text came from, as registered in reference/text-sources.csv. dojLayer is the text layer in the PDF as DOJ released it; other values name an OCR engine. Stored in the folder name. |
| `text` | string | stored | 1 (working) | The page's text as the source gives it, stamp included, in the source's own order. Never leaves the working tier. Until redaction boxes exist, treated as possibly containing redacted content. |
| `wordRows` | int32 | derived | 3 (public) | Number of rows the page has in words for this text source. |

## pageTextMeasures

- Layer: 1
- Schema version: 1
- Primary key: `dataSet`, `fileId`, `pageNo`, `textSource`
- Folders: `textSource`, `dataSet` (outermost first; stored in folder names, not inside the Parquet files)
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per page per text source: counts and the stamp, computed from words by the derive stage with the thresholds in config.yaml (layer1Derive). A page the reader failed on has nulls. Working tier as a whole until redaction boxes exist (phase-1-spec.md section 3).

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `pageNo` | int32 | derived | 3 (public) | Page number within the file, starting at 1. |
| `textSource` | string | stored | 3 (public) | Where the text came from, as registered in reference/text-sources.csv. dojLayer is the text layer in the PDF as DOJ released it; other values name an OCR engine. Stored in the folder name. |
| `wordCount` | int32 | derived | 3 (public) | Words on the page, stamp words excluded. |
| `charCount` | int32 | derived | 3 (public) | Characters in those words (white space is never part of a word). |
| `hasText` | bool | derived | 3 (public) | charCount is above the threshold layer1Derive.hasTextMinChars (20). |
| `alphaWordShare` | float32 | derived | 3 (public) | Share of the non-stamp words that are 2 to 15 letters and nothing else; a rough measure of text quality. Null when wordCount is 0. |
| `wordBoxCoverage` | float32 | derived | 3 (public) | Summed area of the non-stamp word boxes over the page area, capped at 1; 0 when there are no words. Low values on a page with an image mean most of the picture has no text over it. |
| `stampNumber` | int64 | derived | 3 (public) | EFTA number read from the page's stamp; null when no stamp is found. |
| `stampMatches` | bool | derived | 3 (public) | stampNumber equals pages.eftaExpected; null when no stamp is found. A mismatch is a finding, not an error. |
| `stampCandidates` | int32 | derived | 3 (public) | Stamp-shaped words on the page, visible or not. |
| `stampFoundBy` | string | derived | 3 (public) | visible when the stamp is a visibly drawn candidate, invisibleOnly when the page has only hidden candidates; null when no stamp is found. |
| `visibleStampChars` | int32 | derived | 3 (public) | Characters of visibly drawn stamp words. |
| `visibleOtherChars` | int32 | derived | 3 (public) | Characters of visibly drawn words that are not stamp words. 0 on a page whose only visible text is the stamp. |

## pages

- Layer: 1
- Schema version: 2
- Primary key: `dataSet`, `fileId`, `pageNo`
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per page of every file the read stage opened, as read from the PDF. Nothing here is a judgment: thresholds and the stamp live in pageTextMeasures and pageObjectMeasures. A page the reader failed on keeps its row, with readError set and the other columns null. Working tier as a whole until redaction boxes exist (phase-1-spec.md section 3).

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `pageNo` | int32 | derived | 3 (public) | Page number within the file, starting at 1. |
| `eftaExpected` | int64 | derived | 3 (public) | EFTA number expected on the page: fileId plus pageNo minus 1. |
| `pageWidth` | int32 | stored | 3 (public) | Page width as displayed (after rotation), in hundredths of a PDF point. |
| `pageHeight` | int32 | stored | 3 (public) | Page height as displayed, in hundredths of a PDF point. |
| `rotation` | int32 | stored | 3 (public) | Page rotation in degrees (0, 90, 180, or 270). Every position in the layer 1 tables is already on the rotated page. |
| `mediaWidth` | int32 | stored | 3 (public) | Width of the page's media box before rotation, in hundredths of a PDF point. |
| `mediaHeight` | int32 | stored | 3 (public) | Height of the page's media box before rotation, in hundredths of a PDF point. |
| `mediaX0` | int32 | stored | 3 (public) | Left edge of the page's media box in the PDF's own coordinates, in hundredths of a PDF point. Usually 0. |
| `mediaY0` | int32 | stored | 3 (public) | Bottom edge of the page's media box in the PDF's own coordinates (measured upward), in hundredths of a PDF point. Usually 0. |
| `cropOffsetX` | int32 | stored | 3 (public) | Distance from the left edge of the media box to the left edge of the crop box, before rotation, in hundredths of a PDF point. 0 when the page has no crop box. |
| `cropOffsetY` | int32 | stored | 3 (public) | Distance from the top edge of the media box down to the top edge of the crop box, before rotation, in hundredths of a PDF point. 0 when the page has no crop box. |
| `cropWidth` | int32 | stored | 3 (public) | Width of the page's crop box before rotation, in hundredths of a PDF point. Equal to mediaWidth when the page has no crop box. |
| `cropHeight` | int32 | stored | 3 (public) | Height of the page's crop box before rotation, in hundredths of a PDF point. Equal to mediaHeight when the page has no crop box. |
| `cropDiffers` | bool | stored | 3 (public) | The crop box differs from the media box by more than 0.01 point in width, height, or either offset (cropWidth, cropHeight, cropOffsetX, cropOffsetY against mediaWidth and mediaHeight), so only part of the media box is displayed. A media box that does not start at the origin is not a crop. In schema version 1 this flag was wrong: it was true wherever mediaX0 was not 0. |
| `textPaintsPartlyOutside` | int32 | stored | 3 (public) | Text-drawing operations whose box crosses an edge of the page by more than 0.01 point. The reader cuts such text at the edge, so words and chars can hold a cut word. |
| `textPaintsOutside` | int32 | stored | 3 (public) | Text-drawing operations whose box lies wholly outside the page. Their text is in no row of words, spans, chars, or pageText; it is still in the page's drawing instructions in pdfObjects. |
| `contentLength` | int32 | stored | 3 (public) | Length in bytes of the page's drawing instructions (its content streams, decompressed and joined). |
| `contentSha256` | string | stored | 3 (public) | SHA-256 of those drawing instructions, lowercase hex. Two pages with the same value draw exactly the same things, apart from the images and fonts they refer to. |
| `visibleCharCount` | int32 | stored | 3 (public) | Characters of the PDF's own text layer that are drawn visibly (filled or stroked), white space not counted. |
| `invisibleCharCount` | int32 | stored | 3 (public) | Characters of the PDF's own text layer that are not drawn (the hidden OCR layer), white space not counted. |
| `imageCount` | int32 | stored | 3 (public) | Image objects the page refers to (rows of images for the page). |
| `imagePaintCount` | int32 | stored | 3 (public) | Times an image is painted on the page. It can exceed imageCount when one image is painted twice or an image is written inline. |
| `imagePaintSeq` | int32 | stored | 3 (public) | Position, in the page's paint order (from 0), of the largest image paint. Null when no image is painted. |
| `imageX0` | int32 | stored | 3 (public) | Left edge of the largest image paint, in hundredths of a PDF point on the page as displayed, measured from the top left corner. Null when no image is painted. |
| `imageY0` | int32 | stored | 3 (public) | Top edge of the largest image paint, in the same units. |
| `imageX1` | int32 | stored | 3 (public) | Right edge of the largest image paint, in the same units. |
| `imageY1` | int32 | stored | 3 (public) | Bottom edge of the largest image paint, in the same units. |
| `drawingCount` | int32 | stored | 3 (public) | Vector drawings on the page (rows of drawings for the page). |
| `annotationCount` | int32 | stored | 3 (public) | Annotations and form fields on the page. |
| `linkCount` | int32 | stored | 3 (public) | Links on the page. |
| `paintOpCount` | int32 | stored | 3 (public) | Number of paint operations on the page (filled paths, images, text runs, and so on). |
| `paintOrder` | string | stored | 3 (public) | The page's paint operations in the order they are drawn, with repeats collapsed, for example fill-path>fill-image>ignore-text>fill-text (a background fill, the page image, hidden text, visible text). Later operations are drawn over earlier ones. Cut after 24 steps, ending in >more. |
| `readError` | string | stored | 3 (public) | Class name of the error when the page could not be read; null for a page that was read. The detail is in layer1ReadErrors. |

## pdfObjects

- Layer: 1
- Schema version: 1
- Primary key: `dataSet`, `fileId`, `xref`
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per object of a PDF in its latest saved state: the object's own description as text and, for streams that are not pictures, the stream's content. With the image streams from a copy of the DOJ file, these rows are enough to write the PDF again. Objects that a later save replaced are never read. Image pixels and embedded files are never stored here; their rows carry length and hash only. Empty when config layer1.storePdfObjects is false. Working tier as a whole until redaction boxes exist (phase-1-spec.md section 3).

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `xref` | int32 | stored | 3 (public) | Object number inside the PDF. 0 is the file's trailer. |
| `objectText` | string | stored | 1 (working) | The object's description (its dictionary, array, or value) as PDF text. Null when it could not be read. Working tier: descriptions can hold names and other content. |
| `streamKind` | string | stored | 3 (public) | Null when the object has no stream. stored: the stream's content is in streamBytes, decompressed. raw: the stream could not be decompressed, so streamBytes holds it as stored. image: a picture (withheld). embeddedFile: a file attached to the PDF (withheld). internal: the PDF's own packing of objects and its object table (withheld; every object it holds has its own row). |
| `streamBytes` | binary | stored | 1 (working) | Content of the stream when streamKind is stored or raw; null otherwise. Page drawing instructions hold the hidden text of the page, so this never leaves the working tier. |
| `streamLength` | int64 | stored | 3 (public) | Length in bytes of streamBytes. Null when nothing is stored. |
| `rawLength` | int64 | stored | 3 (public) | Length in bytes of the stream as stored in the PDF (still compressed). Null when the object has no stream. |
| `rawSha256` | string | stored | 1 (working) | SHA-256 of the stream as stored in the PDF, lowercase hex, for checking a rebuilt file against the original. Null when the object has no stream. |

## pilotWords

- Layer: 1
- Schema version: 0
- Primary key: `dataSet`, `fileId`, `pageNo`, `blockNo`, `lineNo`, `wordNo`
- Status: pilot only. The schema of the phase 0 word-extraction pilot (named words, version 0, until phase 1); its tables are thrown away. The layer 1 table is words, version 1.
- One row per word of a page's text layer, with its position, as the phase 0 pilot wrote it. Positions are in points on the page before rotation.

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file. |
| `pageNo` | int32 | derived | 3 (public) | Page number within the file, starting at 1. |
| `blockNo` | int32 | stored | 1 (working) | Text block number on the page, as reported by the text layer reader. |
| `lineNo` | int32 | stored | 1 (working) | Line number within the block. |
| `wordNo` | int32 | stored | 1 (working) | Word number within the line. |
| `text` | string | stored | 1 (working) | The word as read. Until redaction boxes exist, treated as possibly containing redacted content. |
| `x0` | float32 | stored | 1 (working) | Left edge of the word's box, in PDF points from the left of the page before rotation. |
| `y0` | float32 | stored | 1 (working) | Top edge of the word's box, in PDF points from the top of the page before rotation. |
| `x1` | float32 | stored | 1 (working) | Right edge of the word's box, in PDF points. |
| `y1` | float32 | stored | 1 (working) | Bottom edge of the word's box, in PDF points. |
| `textSource` | string | stored | 3 (public) | Where the text came from. dojLayer is the text layer in the PDF as DOJ released it. |

## protectedPages

- Layer: 1
- Schema version: 0
- Primary key: `dataSet`, `fileId`, `pageNo`
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- Status: provisional. The definition is made final after OCR has run.
- The protected-page list (phase-1-spec.md section 6): pages no person and no agentic LLM may open, render, or be shown. Version 0 is provisional. Never leaves the working tier, and reports hold counts only.

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 1 (working) | Data set of the file. |
| `fileId` | int64 | derived | 1 (working) | First EFTA page number of the file, from the file name. |
| `pageNo` | int32 | derived | 1 (working) | Page number within the file, starting at 1. |
| `reason` | string | derived | 1 (working) | Why the page is listed, joined by +: noText (an image and no usable text), lowText (an image, and text below both thresholds in config.yaml protectedPages), readError (the page could not be read, so its content is unknown). |
| `definitionVersion` | int32 | derived | 1 (working) | Version of the definition that listed the page (config.yaml protectedPages.definitionVersion). |

## readErrors

- Layer: 1
- Schema version: 1
- Primary key: `dataSet`, `fileId`, `pageNo`, `errorType`
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per file or page the layer 1 read stage could not read; the run continues past it. Written as layer1ReadErrors. A file that cannot be opened has a row with pageNo 0 and no row in fileMetadata. A page that cannot be read has a row here and keeps its row in pages, with readError set.

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `pageNo` | int32 | derived | 3 (public) | Page that failed, starting at 1; 0 when the whole file could not be opened. For a file read in several parts, a later part that cannot open the file reports its first page. |
| `errorType` | string | stored | 3 (public) | Class name of the error raised, for example FileDataError, or Sha256Mismatch when a later part of a long file finds other bytes than layer 0 lists. |
| `fileName` | string | stored | 3 (public) | Name of the file. |
| `errorText` | string | stored | 1 (working) | Error text, cut to 500 characters. Working tier because library messages can quote file content. |

## spans

- Layer: 1
- Schema version: 1
- Primary key: `dataSet`, `fileId`, `pageNo`, `textSource`, `blockNo`, `lineNo`, `spanNo`
- Folders: `textSource`, `dataSet` (outermost first; stored in folder names, not inside the Parquet files)
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per text run (span) per text source: a stretch of text in one font, size, and drawing mode, as the reader reports it. Words point to their run through blockNo, lineNo, and spanNo. Working tier as a whole until redaction boxes exist (phase-1-spec.md section 3).

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `pageNo` | int32 | derived | 3 (public) | Page number within the file, starting at 1. |
| `textSource` | string | stored | 3 (public) | Where the text came from, as registered in reference/text-sources.csv. dojLayer is the text layer in the PDF as DOJ released it; other values name an OCR engine. Stored in the folder name. |
| `blockNo` | int32 | stored | 1 (working) | Text block number on the page. |
| `lineNo` | int32 | stored | 1 (working) | Line number within the block. |
| `spanNo` | int32 | stored | 1 (working) | Run number within the line, from 0. |
| `text` | string | stored | 1 (working) | The run's characters, white space included, unchanged. |
| `charCount` | int32 | stored | 3 (public) | Number of characters in the run (its rows in chars). |
| `x0` | int32 | stored | 1 (working) | Left edge of the run's box, in hundredths of a PDF point on the page as displayed, measured from the top left corner. |
| `y0` | int32 | stored | 1 (working) | Top edge of the run's box, in the same units. |
| `x1` | int32 | stored | 1 (working) | Right edge of the run's box, in the same units. |
| `y1` | int32 | stored | 1 (working) | Bottom edge of the run's box, in the same units. |
| `originX` | int32 | stored | 1 (working) | Horizontal position of the run's starting point on its baseline, in hundredths of a PDF point on the page as displayed, measured from the top left corner. |
| `originY` | int32 | stored | 1 (working) | Vertical position of that starting point, in the same units. |
| `fontName` | string | stored | 3 (public) | Font name as the reader reports it. |
| `fontSize` | int32 | stored | 3 (public) | Font size in hundredths of a point. |
| `fontFlags` | int32 | stored | 3 (public) | The reader's font flags as a whole number: 1 superscript, 2 italic, 4 serifed, 8 monospaced, 16 bold, added together. |
| `charFlags` | int32 | stored | 3 (public) | The reader's character flags as a whole number: 16 filled, 32 stroked, 64 clipped, and others, added together. |
| `color` | int32 | stored | 3 (public) | Text color, packed as red * 65536 + green * 256 + blue. |
| `alpha` | int32 | stored | 3 (public) | Opacity of the text, 0 (not drawn) to 255 (solid). |
| `ascender` | int32 | stored | 3 (public) | Font ascender in thousandths of the font size. |
| `descender` | int32 | stored | 3 (public) | Font descender in thousandths of the font size (negative below the baseline). |
| `dirX` | int32 | stored | 3 (public) | Writing direction of the run's line on the displayed page, horizontal part, in thousandths: 1000, 0 is left to right. |
| `dirY` | int32 | stored | 3 (public) | Vertical part of the writing direction, in thousandths; positive is downward. |
| `writingMode` | int32 | stored | 3 (public) | 0 for horizontal writing, 1 for vertical. |
| `isVisible` | bool | stored | 3 (public) | The run is drawn visibly (filled or stroked, and not fully transparent). |

## stamps

- Layer: 1
- Schema version: 1
- Primary key: `dataSet`, `fileId`, `pageNo`, `textSource`, `candidateNo`
- Folders: `textSource`, `dataSet` (outermost first; stored in folder names, not inside the Parquet files)
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per stamp candidate: a word, or two neighboring words on one line, that reads EFTA followed by 8 digits. Computed from words by the derive stage; no PDF is opened. Working tier as a whole until redaction boxes exist (phase-1-spec.md section 3).

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `pageNo` | int32 | derived | 3 (public) | Page number within the file, starting at 1. |
| `textSource` | string | stored | 3 (public) | Where the text came from, as registered in reference/text-sources.csv. dojLayer is the text layer in the PDF as DOJ released it; other values name an OCR engine. Stored in the folder name. |
| `candidateNo` | int32 | derived | 3 (public) | Number of the candidate on the page, from 1, in word order. |
| `blockNo` | int32 | derived | 1 (working) | blockNo of the candidate's first word in words. |
| `lineNo` | int32 | derived | 1 (working) | lineNo of the candidate's first word. |
| `wordNo` | int32 | derived | 1 (working) | wordNo of the candidate's first word. |
| `wordCount` | int32 | derived | 3 (public) | 1 when one word holds the whole stamp, 2 when EFTA and the digits are separate words. |
| `stampNumber` | int64 | derived | 3 (public) | The 8 digits as a number. |
| `isVisible` | bool | derived | 3 (public) | Every word of the candidate is drawn visibly. |
| `bottom` | int32 | derived | 3 (public) | Bottom edge of the candidate, in hundredths of a point from the top of the page as displayed. |
| `isChosen` | bool | derived | 3 (public) | This candidate is the page's stamp: a visible candidate if there is one, otherwise any; among those, the one nearest the bottom of the page (phase-1-spec.md section 5). |
| `matchesChosen` | bool | derived | 3 (public) | The candidate carries the same number as the chosen one. Words of such candidates are the page's stamp words and are left out of the text counts. |

## words

- Layer: 1
- Schema version: 1
- Primary key: `dataSet`, `fileId`, `pageNo`, `textSource`, `blockNo`, `lineNo`, `wordNo`
- Folders: `textSource`, `dataSet` (outermost first; stored in folder names, not inside the Parquet files)
- Table tier: 1 (working). The whole table stays at or below this tier, whatever the column tiers say.
- One row per word per text source, with its position. The block, line, and word numbers are the reader's own and identify a word only for one reader version; reference/text-sources.csv records that version and the stage refuses to run with another. Working tier as a whole until redaction boxes exist (phase-1-spec.md section 3).

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. |
| `pageNo` | int32 | derived | 3 (public) | Page number within the file, starting at 1. |
| `textSource` | string | stored | 3 (public) | Where the text came from, as registered in reference/text-sources.csv. dojLayer is the text layer in the PDF as DOJ released it; other values name an OCR engine. Stored in the folder name. |
| `blockNo` | int32 | stored | 1 (working) | Text block number on the page, as the reader reports it. |
| `lineNo` | int32 | stored | 1 (working) | Line number within the block. |
| `wordNo` | int32 | stored | 1 (working) | Word number within the line. |
| `text` | string | stored | 1 (working) | The word as read, unchanged. Until redaction boxes exist, treated as possibly containing redacted content. |
| `x0` | int32 | stored | 1 (working) | Left edge of the word's box, in hundredths of a PDF point on the page as displayed, measured from the top left corner. |
| `y0` | int32 | stored | 1 (working) | Top edge of the word's box, in the same units. |
| `x1` | int32 | stored | 1 (working) | Right edge of the word's box, in the same units. |
| `y1` | int32 | stored | 1 (working) | Bottom edge of the word's box, in the same units. |
| `spanNo` | int32 | stored | 1 (working) | Number, within the line, of the text run in spans that holds the middle of the word. Null when the run could not be found. |
| `isVisible` | bool | stored | 1 (working) | The word is drawn visibly (filled or stroked), not as hidden text. Taken from the text run that holds the middle of the word. Null when the run could not be found. For an OCR engine's words, null. |
| `fontSize` | int32 | stored | 1 (working) | Font size of the text run that holds the middle of the word, in hundredths of a point. Null when the run could not be found or font sizes are not stored (config layer1.storeWordFontSize). |

## errors

- Layer: all
- Schema version: 1
- Primary key: `dataSet`, `fileName`, `errorType`
- One row per file a stage could not process. Each stage writes its own copy, named after the stage (for example wordPilotErrors); the run continues past a failed file.

| Column | Type | Kind | Tier | Definition |
|---|---|---|---|---|
| `dataSet` | string | stored | 3 (public) | Data set of the file that failed. |
| `fileName` | string | stored | 3 (public) | Name of the file that failed. |
| `fileId` | int64 | derived | 3 (public) | First EFTA page number of the file, from the file name. Null when the name does not follow the EFTA pattern. |
| `errorType` | string | stored | 3 (public) | Class name of the exception raised, for example FileDataError. |
| `errorText` | string | stored | 1 (working) | Exception text, cut to 500 characters. Kept in the working tier because library messages can quote file content. |
