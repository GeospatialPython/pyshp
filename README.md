# PyShp

The Python Shapefile Library (PyShp) reads and writes ESRI Shapefiles in pure Python.

![pyshp logo](http://4.bp.blogspot.com/_SBi37QEsCvg/TPQuOhlHQxI/AAAAAAAAAE0/QjFlWfMx0tQ/S350/GSP_Logo.png "PyShp")

![Tests passed](https://github.com/GeospatialPython/pyshp/actions/workflows/run_checks_build_and_test.yml/badge.svg)
[![Coverage](https://img.shields.io/endpoint?url=https://gist.githubusercontent.com/JamesParrott-machine-account/9fdb668e1c5592d100b9af2e54fd166c/raw/covbadge.json)](https://github.com/GeospatialPython/pyshp/actions?query=workflow%3ACoverage)
[![PyPI version](https://img.shields.io/pypi/v/pyshp.svg)](https://pypi.org/project/pyshp/)
[![PyPI downloads](https://img.shields.io/pypi/dm/pyshp.svg)](https://pypistats.org/packages/pyshp)
[![License](https://img.shields.io/pypi/l/pyshp.svg)](https://github.com/GeospatialPython/pyshp/blob/master/LICENSE.TXT)

- **Author**: [Joel Lawhead](https://github.com/GeospatialPython)
- **Maintainers**: [James Parrott](https://github.com/JamesParrott) & [Karim Bahgat](https://github.com/karimbahgat)
- **Version**: 3.2.1.dev
- **Date**: 30th Dec 2026
- **License**: [MIT](https://github.com/GeospatialPython/pyshp/blob/master/LICENSE.TXT)

## Contents

- [Overview](#overview)
- [Version Changes](#version-changes)
- [The Basics](#the-basics)
	- [Reading Shapefiles](#reading-shapefiles)
		- [The Reader Class](#the-reader-class)
			- [Reading Shapefiles from Local Files](#reading-shapefiles-from-local-files)
			- [Reading Shapefiles from Zip Files](#reading-shapefiles-from-zip-files)
			- [Reading Shapefiles from URLs](#reading-shapefiles-from-urls)
			- [Reading Shapefiles from File-Like Objects](#reading-shapefiles-from-file-like-objects)
			- [Reading Shapefiles Using the Context Manager](#reading-shapefiles-using-the-context-manager)
			- [Reading Shapefile Meta-Data](#reading-shapefile-meta-data)
		- [Reading Geometry](#reading-geometry)
		- [Reading Records](#reading-records)
		- [Reading Geometry and Records Simultaneously](#reading-geometry-and-records-simultaneously)
	- [Writing Shapefiles](#writing-shapefiles)
		- [The Writer Class](#the-writer-class)
			- [Writing Shapefiles to Local Files](#writing-shapefiles-to-local-files)
			- [Writing Shapefiles to File-Like Objects](#writing-shapefiles-to-file-like-objects)
			- [Writing Shapefiles Using the Context Manager](#writing-shapefiles-using-the-context-manager)
			- [Setting the Shape Type](#setting-the-shape-type)
		- [Adding Records](#adding-records)
		- [Adding Geometry](#adding-geometry)
		- [Geometry and Record Balancing](#geometry-and-record-balancing)
- [Advanced Use](#advanced-use)
    - [Common Errors and Fixes](#common-errors-and-fixes)
        - [Warnings and Logging](#warnings-and-logging)
        - [Shapefile Encoding Errors](#shapefile-encoding-errors)
	- [Reading Large Shapefiles](#reading-large-shapefiles)
		- [Iterating through a shapefile](#iterating-through-a-shapefile)
		- [Limiting which fields to read](#limiting-which-fields-to-read)
		- [Attribute filtering](#attribute-filtering)
		- [Spatial filtering](#spatial-filtering)
	- [Writing large shapefiles](#writing-large-shapefiles)
		- [Merging multiple shapefiles](#merging-multiple-shapefiles)
		- [Editing shapefiles](#editing-shapefiles)
	- [3D and Other Geometry Types](#3d-and-other-geometry-types)
    	- [Shapefiles with measurement (M) values](#shapefiles-with-measurement-m-values)
		- [Shapefiles with elevation (Z) values](#shapefiles-with-elevation-z-values)
		- [3D MultiPatch Shapefiles](#3d-multipatch-shapefiles)
- [Testing](#testing)
- [Contributors](#contributors)


# Overview

The Python Shapefile Library (PyShp) provides read and write support for the
Esri Shapefile format. The Shapefile format is a popular Geographic
Information System vector data format created by Esri. For more information
about this format please read the well-written "ESRI Shapefile Technical
Description - July 1998" located at [http://www.esri.com/library/whitepapers/p
dfs/shapefile.pdf](http://www.esri.com/library/whitepapers/pdfs/shapefile.pdf)
. The Esri document describes the shp and shx file formats. However a third
file format called dbf is also required. This format is documented on the web
as the "XBase File Format Description" and is a simple file-based database
format created in the 1960's. For more on this specification see: [http://www.clicketyclick.dk/databases/xbase/format/index.html](http://www.clicketyclick.dk/databases/xbase/format/index.html)

Both the Esri and XBase file-formats are very simple in design and memory
efficient which is part of the reason the shapefile format remains popular
despite the numerous ways to store and exchange GIS data available today.

This document provides examples for using PyShp to read and write shapefiles. However
many more examples are continually added to the blog [http://GeospatialPython.com](http://GeospatialPython.com),
and by searching for PyShp on [https://gis.stackexchange.com](https://gis.stackexchange.com).

Currently the sample census blockgroup shapefile referenced in the examples is available on the GitHub project site at
[https://github.com/GeospatialPython/pyshp](https://github.com/GeospatialPython/pyshp). These
examples are straight-forward and you can also easily run them against your
own shapefiles with minimal modification.

Important: If you are new to GIS you should read about map projections.
Please visit: [https://github.com/GeospatialPython/pyshp/wiki/Map-Projections](https://github.com/GeospatialPython/pyshp/wiki/Map-Projections)

I sincerely hope this library eliminates the mundane distraction of simply
reading and writing data, and allows you to focus on the challenging and FUN
part of your geospatial project.

# Recent version Changes
See also the Older version Changes section below

## 3.2.1
### Features
 - New ShpEditor class.  Supports in-place appending (normal shape writing), truncation, and
 overwriting of identically sized shapes for all file objects.  For io.BytesIO and files
 on disk, also supports shape insertion, deletion, and overwriting with shapes of any size.
 - ShpReader can be notified when out of date, and its headers_cache cleared and re-read if
 the .shp file changes.
 - Shx files headers' shape type, BBox, MBox, and ZBox are now visible.
 - Non-strict Readers warn instead of raising an exception, if Dbf
 terminator byte missing, or if the declared file size is too big.
 - Polylines, Polygons, now make visible lines, lines_2D and lines_3D generators.
### File types
 - Readers now support .shz files as well as .zip files (@chainyo).
### Python 3.10 dropped
 - Python's 3.11 `Self` and `*`'d types allowed the codebase to be cleaned up
### Fixes
 - Some bugs in Shapefile._from_geojson fixed.  It now processes the test GeoJSON data.

## 3.2.0
*Final version to support Python 3.10*
### Writing data
 - Writer instances (plus Shp, Shx & DbfWriters) no longer overwrite existing files, and should be able to continue writing (appending shapes and records) to existing shapefiles.
 - Dates (in attribute records) can now be specified as tuples (of three integers).
 - Allow fields to be empty in Writer and DbfWriter if require_fields=False.
 - Writer and DbfWriter can customise version and last_updated date.
### Type hints
 - Readers and Writers now preserve their types when used as context managers (@chainyo)
 - Tests now statically typed.
 - Reader and ShpReader shape methods accept lists, tuples of 4 floats etc. for bbox.
 - Writer and DbfWriter accept None as a Dbf record value (mostly to indicate "missing").
### Testing
 - Treat warnings as exceptions in all tests except network tests.
 - Added Coverage to CI.
### Fixes
 - Fix off by one bug in _truncate_utf8_str_encoding

## 3.1.14
### Feature
 - In strict mode, all Writers check the length of the files they wrote before exiting (or in .close).

# The Basics

Before doing anything you must import the library.


	>>> import shapefile

The examples below will use a shapefile created from the U.S. Census Bureau
Blockgroups data set near San Francisco, CA and available in the git
repository of the PyShp GitHub site.

## Reading Shapefiles

### The Reader Class

#### Reading Shapefiles from Local Files

To read a shapefile create a new "Reader" object and pass it the name of an
existing shapefile. The shapefile format is actually a collection of three
files. You specify the base filename of the shapefile or the complete filename
of any of the shapefile component files.


	>>> sf = shapefile.Reader("tests/shapefiles/blockgroups")

OR


	>>> sf = shapefile.Reader("tests/shapefiles/blockgroups.shp")

OR


	>>> sf = shapefile.Reader("tests/shapefiles/blockgroups.dbf")

OR any of the other 5+ formats which are potentially part of a shapefile. The
library does not care about file extensions. You can also specify that you only
want to read some of the file extensions through the use of keyword arguments:


	>>> sf = shapefile.Reader(dbf="tests/shapefiles/blockgroups.dbf")

#### Reading Shapefiles from Zip Files

If your shapefile is wrapped inside a zip file, the library is able to handle that too, meaning you don't have to worry about unzipping the contents:


	>>> sf = shapefile.Reader("tests/shapefiles/blockgroups.zip")

If the zip file contains multiple shapefiles, just specify which shapefile to read by additionally specifying the relative path after the ".zip" part:


	>>> sf = shapefile.Reader("tests/shapefiles/blockgroups_multishapefile.zip/blockgroups2.shp")

#### Reading Shapefiles from URLs

Finally, you can use all of the above methods to read shapefiles directly from the internet, by giving a url instead of a local path, e.g.:


	>>> # from a zipped shapefile on website
	>>> sf = shapefile.Reader("https://github.com/JamesParrott/PyShp_test_shapefile/raw/refs/heads/main/gadm41_ATA_shp.zip")

	>>> # from a shapefile collection of files in a github repository
	>>> sf = shapefile.Reader("https://pubs.usgs.gov/of/2000/of00-006/gisdata/coverage/airports.shp")

This will automatically download the file(s) to a temporary location before reading, saving you a lot of time and repetitive boilerplate code when you just want quick access to some external data.

#### Reading Shapefiles from File-Like Objects

You can also load shapefiles from any Python file-like object using keyword
arguments to specify any of the three files. This feature is very powerful and
allows you to custom load shapefiles from arbitrary storage formats, such as a protected url or zip file, a serialized object, or in some cases a database.


	>>> myshp = open("tests/shapefiles/blockgroups.shp", "rb")
	>>> mydbf = open("tests/shapefiles/blockgroups.dbf", "rb")
	>>> r = shapefile.Reader(shp=myshp, dbf=mydbf)

Notice in the examples above the shx file is never used. The shx file is a
very simple fixed-record index for the variable-length records in the shp
file. This file is optional for reading. If it's available PyShp will use the
shx file to access shape records a little faster but will do just fine without
it.

#### Reading Shapefiles Using the Context Manager

The "Reader" class can be used as a context manager, to ensure open file
objects are properly closed when done reading the data:

    >>> with shapefile.Reader("tests/shapefiles/blockgroups.shp") as shp:
    ...     print(shp)
    shapefile Reader
        663 shapes (type 'POLYGON')
        663 records (44 fields)

#### Reading Shapefile Meta-Data

Shapefiles have a number of attributes for inspecting the file contents.
A shapefile is a container for a specific type of geometry, and this can be checked using the
shapeType attribute.


	>>> sf = shapefile.Reader("tests/shapefiles/blockgroups.dbf")
	>>> sf.shapeType
	5

Shape types are represented by numbers between 0 and 31 as defined by the
shapefile specification and listed below. It is important to note that the numbering system has
several reserved numbers that have not been used yet, therefore the numbers of
the existing shape types are not sequential:

- NULL = 0
- POINT = 1
- POLYLINE = 3
- POLYGON = 5
- MULTIPOINT = 8
- POINTZ = 11
- POLYLINEZ = 13
- POLYGONZ = 15
- MULTIPOINTZ = 18
- POINTM = 21
- POLYLINEM = 23
- POLYGONM = 25
- MULTIPOINTM = 28
- MULTIPATCH = 31

Based on this we can see that our blockgroups shapefile contains
Polygon type shapes. The shape types are also defined as constants in
the shapefile module, so that we can compare types more intuitively:


	>>> sf.shapeType == shapefile.POLYGON
	True

For convenience, you can also get the name of the shape type as a string:


	>>> sf.shapeTypeName == 'POLYGON'
	True

Other pieces of meta-data that we can check include the number of features
and the bounding box area the shapefile covers:


	>>> len(sf)
	663
	>>> sf.bbox
	BBox(xmin=-122.515048, ymin=37.652916, xmax=-122.327622, ymax=37.863433)

Finally, if you would prefer to work with the entire shapefile in a different
format, you can convert all of it to a GeoJSON dictionary, although you may lose
some information in the process, such as z- and m-values:


	>>> sf.__geo_interface__['type']
	'FeatureCollection'

### Reading Geometry

A shapefile's geometry is the collection of points or shapes made from
vertices and implied arcs representing physical locations. All types of
shapefiles just store points. The metadata about the points determine how they
are handled by software.

You can get a list of the shapefile's geometry by calling the shapes()
method.


	>>> shapes = sf.shapes()

The shapes method returns a list of Shape objects describing the geometry of
each shape record.


	>>> len(shapes)
	663

To read a single shape by calling its index use the shape() method. The index
is the shape's count from 0. So to read the 8th shape record you would use its
index which is 7.


	>>> s = sf.shape(7)
	>>> s
	Polygon #7


	>>> # Read the bbox of the 8th shape to verify
	>>> s.bbox
	BBox(xmin=-122.449637, ymin=37.80149, xmax=-122.442109, ymax=37.807958)
	>>> # Round coordinates to 3 decimal places
	>>> [f'{coord:.3f}' for coord in s.bbox]
	['-122.450', '37.801', '-122.442', '37.808']

Each shape record (except Points) contains the following attributes. Records of
shapeType Point do not have a bounding box 'bbox'.

	>>> for name in dir(shapes[3]):
	...     if not name.startswith('_'):
	...         name
	'bbox'
	'content_length_B'
	'from_byte_stream'
	'lines'
	'lines_2D'
	'lines_3D'
	'oid'
	'parts'
	'points'
	'points_2D'
	'points_3D'
	'record_number'
	'shapeType'
	'shapeTypeName'
	'write_to_byte_stream'

  * `oid`: The shape's index position in the original shapefile.


		>>> shapes[3].oid
		3

  * `shapeType`: an integer representing the type of shape as defined by the
	  shapefile specification.


		>>> shapes[3].shapeType
		5

  * `shapeTypeName`: a string representation of the type of shape as defined by shapeType. Read-only.


		>>> shapes[3].shapeTypeName
		'POLYGON'

  * `bbox`: If the shape type contains multiple points this named tuple describes the
	  lower left (x,y) coordinate and upper right corner coordinate creating a
	  complete box around the points. If the shapeType is a
	  Null (shapeType == 0) then an AttributeError is raised.


		>>> # Get the bounding box of the 4th shape.
		>>> shapes[3].bbox
		BBox(xmin=-122.485792, ymin=37.786931, xmax=-122.446285, ymax=37.811019)
		>>> # Round coordinates to 3 decimal places
		>>> [f'{coord:.3f}' for coord in shapes[3].bbox]
		['-122.486', '37.787', '-122.446', '37.811']

  * `parts`: Parts simply group collections of points into shapes. If the shape
	  record has multiple parts this attribute contains the index of the first
	  point of each part. If there is only one part then a list containing 0 is
	  returned.


		>>> shapes[3].parts
		[0]

  * `points_2D`/`points_3D`: The points_2D and points_3D attributes contain lists
  		of tuples containing (x,y) or (x,y,z) coordinates respectively for each
		point in the shape.  If no z data is available, z is set to 0 is used.

		>>> len(shapes[3].points_2D)
		173
		>>> # Get the 8th point of the fourth shape
		>>> # Truncate coordinates to 3 decimal places
		>>> coords = shapes[3].points_2D[7]
		>>> [f'{coord:.3f}' for coord in coords]
		['-122.471', '37.787']

In most cases, however, if you need to do more than just type or bounds checking, you may want
to convert the geometry to the more human-readable [GeoJSON format](http://geojson.org),
where lines and polygons are grouped for you:


	>>> s = sf.shape(0)
	>>> geoj = s.__geo_interface__
	>>> geoj["type"]
	'MultiPolygon'

The results from the shapes() method similarly supports converting to GeoJSON:


	>>> shapes.__geo_interface__['type']
	'GeometryCollection'

Note: In some cases, if the conversion from shapefile geometry to GeoJSON encountered any problems
or potential issues, a warning message will be displayed with information about the affected
geometry. To ignore or suppress these warnings, you can disable this behavior by setting the
module constant VERBOSE to False:


	>>> shapefile.VERBOSE = False


### Reading Records

A record in a shapefile contains the attributes for each shape in the
collection of geometries. Records are stored in the dbf file. The link between
geometry and attributes is the foundation of all geographic information systems.
This critical link is implied by the order of shapes and corresponding records
in the shp geometry file and the dbf attribute file.

The field names of a shapefile are available as soon as you read a shapefile.
You can call the "fields" attribute of the shapefile as a Python list. Each
field is a Python namedtuple (Field) with the following information:

  * name: the name describing the data at this column index (a string).
  * field_type: a FieldType determining the type of data at this column index. Names can be:
       * "C": Characters, text.
	   * "N": Numbers, with or without decimals.
	   * "F": Floats (same as "N").
	   * "L": Logical, for boolean True/False values.
	   * "D": Dates.
	   * "M": Memo, has no meaning within a GIS and is part of the xbase spec instead.
  * size: Field length: the length of the data found at this column index. Older GIS
	   software may truncate this length to 8 or 11 characters for "Character"
	   fields.
  * deci: Decimal length. The number of decimal places found in "Number" fields.

A new field can be created as follows:

	>>> shapefile.Field("Population", "N", 10,0)
	Field(name="Population", field_type=FieldType.N, size=10, decimal=0)

Using this method the conversion from string to enum is done automatically.

To see the fields for the Reader object above (sf) call the "data_fields"
attribute:

	>>> sf.data_fields
	[Field(name="AREA", field_type=FieldType.N, size=18, decimal=5), Field(name="BKG_KEY", field_type=FieldType.C, size=12, decimal=0), Field(name="POP1990", field_type=FieldType.N, size=9, decimal=0), Field(name="POP90_SQMI", field_type=FieldType.N, size=10, decimal=1), Field(name="HOUSEHOLDS", field_type=FieldType.N, size=9, decimal=0), Field(name="MALES", field_type=FieldType.N, size=9, decimal=0), Field(name="FEMALES", field_type=FieldType.N, size=9, decimal=0), Field(name="WHITE", field_type=FieldType.N, size=9, decimal=0), Field(name="BLACK", field_type=FieldType.N, size=8, decimal=0), Field(name="AMERI_ES", field_type=FieldType.N, size=7, decimal=0), Field(name="ASIAN_PI", field_type=FieldType.N, size=8, decimal=0), Field(name="OTHER", field_type=FieldType.N, size=8, decimal=0), Field(name="HISPANIC", field_type=FieldType.N, size=8, decimal=0), Field(name="AGE_UNDER5", field_type=FieldType.N, size=8, decimal=0), Field(name="AGE_5_17", field_type=FieldType.N, size=8, decimal=0), Field(name="AGE_18_29", field_type=FieldType.N, size=8, decimal=0), Field(name="AGE_30_49", field_type=FieldType.N, size=8, decimal=0), Field(name="AGE_50_64", field_type=FieldType.N, size=8, decimal=0), Field(name="AGE_65_UP", field_type=FieldType.N, size=8, decimal=0), Field(name="NEVERMARRY", field_type=FieldType.N, size=8, decimal=0), Field(name="MARRIED", field_type=FieldType.N, size=9, decimal=0), Field(name="SEPARATED", field_type=FieldType.N, size=7, decimal=0), Field(name="WIDOWED", field_type=FieldType.N, size=8, decimal=0), Field(name="DIVORCED", field_type=FieldType.N, size=8, decimal=0), Field(name="HSEHLD_1_M", field_type=FieldType.N, size=8, decimal=0), Field(name="HSEHLD_1_F", field_type=FieldType.N, size=8, decimal=0), Field(name="MARHH_CHD", field_type=FieldType.N, size=8, decimal=0), Field(name="MARHH_NO_C", field_type=FieldType.N, size=8, decimal=0), Field(name="MHH_CHILD", field_type=FieldType.N, size=7, decimal=0), Field(name="FHH_CHILD", field_type=FieldType.N, size=7, decimal=0), Field(name="HSE_UNITS", field_type=FieldType.N, size=9, decimal=0), Field(name="VACANT", field_type=FieldType.N, size=7, decimal=0), Field(name="OWNER_OCC", field_type=FieldType.N, size=8, decimal=0), Field(name="RENTER_OCC", field_type=FieldType.N, size=8, decimal=0), Field(name="MEDIAN_VAL", field_type=FieldType.N, size=7, decimal=0), Field(name="MEDIANRENT", field_type=FieldType.N, size=4, decimal=0), Field(name="UNITS_1DET", field_type=FieldType.N, size=8, decimal=0), Field(name="UNITS_1ATT", field_type=FieldType.N, size=7, decimal=0), Field(name="UNITS2", field_type=FieldType.N, size=7, decimal=0), Field(name="UNITS3_9", field_type=FieldType.N, size=8, decimal=0), Field(name="UNITS10_49", field_type=FieldType.N, size=8, decimal=0), Field(name="UNITS50_UP", field_type=FieldType.N, size=8, decimal=0), Field(name="MOBILEHOME", field_type=FieldType.N, size=7, decimal=0)]

From this, e.g. to get a list of all field names:

	>>> fieldnames = [f.name for f in sf.data_fields]

The first byte of each dbf file record is a "DeletionFlag".  To preserve compatibility with older
versions of PyShp, a list of fields starting with this pseudo-field is returned by sf.fields.  However,
the DeletionFlag field is very rarely used, has no real purpose for shapefiles (as records and shapes must
be balanced), and so should in most cases be ignored.

You can get a list of the shapefile's records by calling the records() method:


	>>> records = sf.records()

	>>> len(records)
	663

To read a single record, call the record() method with the record's index:

	>>> rec = sf.record(3)

Each record is a list-like Record object containing the values corresponding to each field in
the field list (except the DeletionFlag). A record's values can be accessed by positional indexing or slicing.
For example in the blockgroups shapefile the 2nd and 3rd fields are the blockgroup id
and the 1990 population count of that San Francisco blockgroup:


	>>> rec[1:3]
	['060750601001', 4715]

For simpler access, the fields of a record can also accessed via the name of the field,
either as a key or as an attribute name. The blockgroup id (BKG_KEY) of the blockgroups shapefile
can also be retrieved as:


    >>> rec['BKG_KEY']
    '060750601001'

    >>> rec.BKG_KEY
    '060750601001'

The record values can be easily integrated with other programs by converting it to a field-value dictionary:


	>>> dct = rec.as_dict()
	>>> sorted(dct.items())
	[('AGE_18_29', 1467), ('AGE_30_49', 1681), ('AGE_50_64', 92), ('AGE_5_17', 848), ('AGE_65_UP', 30), ('AGE_UNDER5', 597), ('AMERI_ES', 6), ('AREA', 2.34385), ('ASIAN_PI', 452), ('BKG_KEY', '060750601001'), ('BLACK', 1007), ('DIVORCED', 149), ('FEMALES', 2095), ('FHH_CHILD', 16), ('HISPANIC', 416), ('HOUSEHOLDS', 1195), ('HSEHLD_1_F', 40), ('HSEHLD_1_M', 22), ('HSE_UNITS', 1258), ('MALES', 2620), ('MARHH_CHD', 79), ('MARHH_NO_C', 958), ('MARRIED', 2021), ('MEDIANRENT', 739), ('MEDIAN_VAL', 337500), ('MHH_CHILD', 0), ('MOBILEHOME', 0), ('NEVERMARRY', 703), ('OTHER', 288), ('OWNER_OCC', 66), ('POP1990', 4715), ('POP90_SQMI', 2011.6), ('RENTER_OCC', 3733), ('SEPARATED', 49), ('UNITS10_49', 49), ('UNITS2', 160), ('UNITS3_9', 672), ('UNITS50_UP', 0), ('UNITS_1ATT', 302), ('UNITS_1DET', 43), ('VACANT', 93), ('WHITE', 2962), ('WIDOWED', 37)]

If at a later point you need to check the record's index position in the original
shapefile, you can do this through the "oid" attribute:


	>>> rec.oid
	3

### Reading Geometry and Records Simultaneously

You may want to examine both the geometry and the attributes for a record at
the same time. The shapeRecord() and shapeRecords() method let you do just
that.

Calling the shapeRecords() method will return the geometry and attributes for
all shapes as a list of ShapeRecord objects. Each ShapeRecord instance has a
"shape" and "record" attribute. The shape attribute is a Shape object as
discussed in the first section "Reading Geometry". The record attribute is a
list-like object containing field values as demonstrated in the "Reading Records" section.


	>>> shapeRecs = sf.shapeRecords()

Let's read the blockgroup key and the population for the 4th blockgroup:


	>>> shapeRecs[3].record[1:3]
	['060750601001', 4715]

The results from the shapeRecords() method is a list-like object that can be easily converted
to GeoJSON through the _\_geo_interface\_\_:


	>>> shapeRecs.__geo_interface__['type']
	'FeatureCollection'

The shapeRecord() method reads a single shape/record pair at the specified index.
To get the 4th shape record from the blockgroups shapefile use the third index:


	>>> shapeRec = sf.shapeRecord(3)
	>>> shapeRec.record[1:3]
	['060750601001', 4715]

Each individual shape record also supports the _\_geo_interface\_\_ to convert it to a GeoJSON feature:


	>>> shapeRec.__geo_interface__['type']
	'Feature'


## Writing Shapefiles

### The Writer Class

PyShp tries to be as flexible as possible when writing shapefiles while
maintaining some degree of automatic validation to make sure you don't
accidentally write an invalid file.

PyShp can write just one of the component files such as the shp or dbf file
without writing the others. So in addition to being a complete shapefile
library, it can also be used as a basic dbf (xbase) library. Dbf files are a
common database format which are often useful as a standalone simple database
format. And even shp files occasionally have uses as a standalone format. Some
web-based GIS systems use an user-uploaded shp file to specify an area of
interest. Many precision agriculture chemical field sprayers also use the shp
format as a control file for the sprayer system (usually in combination with
custom database file formats).

#### Writing Shapefiles to Local Files

To create a shapefile you begin by initiating a new Writer instance, passing it
the file path and name to save to:


	>>> w = shapefile.Writer('tests/shapefiles/test/testfile')
	>>> w.field('field1', 'C')

File extensions are optional when reading or writing shapefiles. If you specify
them PyShp ignores them anyway. When you save files you can specify a base
file name that is used for all three file types. Or you can specify a name for
one or more file types:


	>>> w = shapefile.Writer(dbf='tests/shapefiles/test/onlydbf.dbf')
	>>> w.field('field1', 'C')

In that case, any file types not assigned will not
save and only file types with file names will be saved.

#### Writing Shapefiles to File-Like Objects

Just as you can read shapefiles from python file-like objects you can also
write to them:


	>>> try:
	...     from StringIO import StringIO
	... except ImportError:
	...     from io import BytesIO as StringIO
	>>> shp = StringIO()
	>>> shx = StringIO()
	>>> dbf = StringIO()
	>>> w = shapefile.Writer(shp=shp, shx=shx, dbf=dbf)
	>>> w.field('field1', 'C')
	>>> w.record()
	>>> w.null()
	>>> w.close()

	>>> # To read back the files you could call the "StringIO.getvalue()" method later.
	>>> assert shp.getvalue()
	>>> assert shx.getvalue()
	>>> assert dbf.getvalue()

	>>> # In fact, you can read directly from them using the Reader
	>>> r = shapefile.Reader(shp=shp, shx=shx, dbf=dbf)
	>>> len(r)
	1



#### Writing Shapefiles Using the Context Manager

The "Writer" class automatically closes the open files and writes the final headers once it is garbage collected.
In case of a crash and to make the code more readable, it is nevertheless recommended
you do this manually by calling the "close()" method:


	>>> w.close()

Alternatively, you can also use the "Writer" class as a context manager, to ensure open file
objects are properly closed and final headers written once you exit the with-clause:


	>>> with shapefile.Writer("tests/shapefiles/test/contextwriter") as w:
	... 	w.field('field1', 'C')
	... 	pass

#### Setting the Shape Type

The shape type defines the type of geometry contained in the shapefile. All of
the shapes must match the shape type setting.

There are three ways to set the shape type:
  * Set it when creating the class instance.
  * Set it by assigning a value to an existing class instance.
  * Set it automatically to the type of the first non-null shape by saving the shapefile.

To manually set the shape type for a Writer object when creating the Writer:


	>>> w = shapefile.Writer('tests/shapefiles/test/shapetype', shapeType=3)
	>>> w.field('field1', 'C')

	>>> w.shapeType
	3

OR you can set it after the Writer is created:


	>>> w.shapeType = 1

	>>> w.shapeType
	1


### Adding Records

Before you can add records you must first create the fields that define what types of
values will go into each attribute.

There are several different field types, all of which support storing None values as NULL.

Text fields are created using the 'C' type, and the third 'size' argument can be customized to the expected
length of text values to save space:


	>>> w = shapefile.Writer('tests/shapefiles/test/test_fields')
	>>> w.field('TEXT', 'C')
	>>> w.field('SHORT_TEXT', 'C', size=5)
	>>> w.field('LONG_TEXT', 'C', size=250)
	>>> w.null()
	>>> w.record('Hello', 'World', 'World'*50)
	>>> w.close()

	>>> r = shapefile.Reader('tests/shapefiles/test/test_fields')
	>>> assert r.record(0) == ['Hello', 'World', 'World'*50]
	>>> r.close()

Date fields are created using the 'D' type, and can be created using either
date objects, lists, or a YYYYMMDD formatted string.
Field length or decimal have no impact on this type:


	>>> from datetime import date
	>>> w = shapefile.Writer('tests/shapefiles/test/date_field')
	>>> w.field('DATE', 'D')
	>>> w.null()
	>>> w.null()
	>>> w.null()
	>>> w.null()
	>>> w.record(date(1898,1,30))
	>>> w.record([1998,1,30])
	>>> w.record('19980130')
	>>> w.record(None)
	>>> w.close()

	>>> r = shapefile.Reader('tests/shapefiles/test/date_field')
	>>> assert r.record(0) == [date(1898,1,30)]
	>>> assert r.record(1) == [date(1998,1,30)]
	>>> assert r.record(2) == [date(1998,1,30)]
	>>> assert r.record(3) == [None]
	>>> r.close()

Numeric fields are created using the 'N' type (or the 'F' type, which is exactly the same).
By default the fourth decimal argument is set to zero, essentially creating an integer field.
To store floats you must set the decimal argument to the precision of your choice.
To store very large numbers you must increase the field length size to the total number of digits
(including comma and minus).


	>>> w = shapefile.Writer('tests/shapefiles/test/numeric_fields')
	>>> w.field('INT', 'N')
	>>> w.field('LOWPREC', 'N', decimal=2)
	>>> w.field('MEDPREC', 'N', decimal=10)
	>>> w.field('HIGHPREC', 'N', decimal=30)
	>>> w.field('FTYPE', 'F', decimal=10)
	>>> w.field('LARGENR', 'N', 101)
	>>> nr = 1.3217328
	>>> w.null()
	>>> w.null()
	>>> w.record(INT=nr, LOWPREC=nr, MEDPREC=nr, HIGHPREC=-3.2302e-25, FTYPE=nr, LARGENR=int(nr)*10**100)
	>>> w.record(None, None, None, None, None, None)
	>>> w.close()

	>>> r = shapefile.Reader('tests/shapefiles/test/numeric_fields')
	>>> assert r.record(0) == [1, 1.32, 1.3217328, -3.2302e-25, 1.3217328, 10000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000]
	>>> assert r.record(1) == [None, None, None, None, None, None]
	>>> r.close()


Finally, we can create boolean fields by setting the type to 'L'.
This field can take True or False values, or 1 (True) or 0 (False).
None is interpreted as missing.


	>>> w = shapefile.Writer('tests/shapefiles/test/bool_fields')
	>>> w.field('BOOLEAN', 'L')
	>>> w.null()
	>>> w.null()
	>>> w.null()
	>>> w.null()
	>>> w.null()
	>>> w.null()
	>>> w.record(True)
	>>> w.record(1)
	>>> w.record(False)
	>>> w.record(0)
	>>> w.record(None)
	>>> w.record("Nonsense")
	>>> w.close()

	>>> r = shapefile.Reader('tests/shapefiles/test/bool_fields')
	>>> r.record(0)
	Record #0: [True]
	>>> r.record(1)
	Record #1: [True]
	>>> r.record(2)
	Record #2: [False]
	>>> r.record(3)
	Record #3: [False]
	>>> r.record(4)
	Record #4: [None]
	>>> r.record(5)
	Record #5: [None]
	>>> r.close()

You can also add attributes using keyword arguments where the keys are field names.


	>>> w = shapefile.Writer('tests/shapefiles/test/rec_vals_from_kwargs')
	>>> w.field('FIRST_FLD','C', 40)
	>>> w.field('SECOND_FLD','C', 40)
	>>> w.null()
	>>> w.null()
	>>> w.record('First', 'Line')
	>>> w.record(FIRST_FLD='First', SECOND_FLD='Line')
	>>> w.close()

### Adding Geometry

Geometry is added using one of several convenience methods. The "null" method is used
for null shapes, "point" is used for point shapes, "multipoint" is used for multipoint shapes, "line" for lines,
"poly" for polygons.

**Adding a Null shape**

A shapefile may contain some records for which geometry is not available, and may be set using the "null" method.
Because Null shape types (shape type 0) have no geometry the "null" method is called without any arguments.


	>>> w = shapefile.Writer('tests/shapefiles/test/null')
	>>> w.field('name', 'C')

	>>> w.null()
	>>> w.record('nullgeom')

	>>> w.close()

**Adding a Point shape**

Point shapes are added using the "point" method. A point is specified by an x and
y value.


	>>> w = shapefile.Writer('tests/shapefiles/test/point')
	>>> w.field('name', 'C')

	>>> w.point(122, 37)
	>>> w.record('point1')

	>>> w.close()

**Adding a MultiPoint shape**

If your point data allows for the possibility of multiple points per feature, use "multipoint" instead.
These are specified as a list of xy point coordinates.


	>>> w = shapefile.Writer('tests/shapefiles/test/multipoint')
	>>> w.field('name', 'C')

	>>> w.multipoint([[122,37], [124,32]])
	>>> w.record('multipoint1')

	>>> w.close()

**Adding a LineString shape**

For LineString shapefiles, each shape is given as a list of one or more linear features.
Each of the linear features must have at least two points.


	>>> w = shapefile.Writer('tests/shapefiles/test/line')
	>>> w.field('name', 'C')

	>>> w.line([
	...			[[1,5],[5,5],[5,1],[3,3],[1,1]], # line 1
	...			[[3,2],[2,6]] # line 2
	...			])

	>>> w.record('linestring1')

	>>> w.close()

**Adding a Polygon shape**

Similarly to LineString, Polygon shapes consist of multiple polygons, and must be given as a list of polygons.
The main difference is that polygons must have at least 4 points and the last point must be the same as the first.
It's also okay if you forget to repeat the first point at the end; PyShp automatically checks and closes the polygons
if you don't.

It's important to note that for Polygon shapefiles, your polygon coordinates must be ordered in a clockwise direction.
If any of the polygons have holes, then the hole polygon coordinates must be ordered in a counterclockwise direction.
The direction of your polygons determines how shapefile readers will distinguish between polygon outlines and holes.


	>>> w = shapefile.Writer('tests/shapefiles/test/polygon')
	>>> w.field('name', 'C')

	>>> w.poly([
	...	        [[113,24], [112,32], [117,36], [122,37], [118,20]], # poly 1
	...	        [[116,29],[116,26],[119,29],[119,32]], # hole 1
	...         [[15,2], [17,6], [22,7]]  # poly 2
	...        ])
	>>> w.record('polygon1')

	>>> w.close()

**Adding from an existing Shape object**

Finally, geometry can be added by passing an existing "Shape" object to the "shape" method.
You can also pass it any GeoJSON dictionary or _\_geo_interface\_\_ compatible object.
This can be particularly useful for copying from one file to another:


	>>> r = shapefile.Reader('tests/shapefiles/test/polygon')

	>>> w = shapefile.Writer('tests/shapefiles/test/copy')
	>>> w.fields = r.data_fields

	>>> # adding existing Shape objects
	>>> for shaperec in r.iterShapeRecords():
	...     w.record(*shaperec.record)
	...     w.shape(shaperec.shape)

	>>> # or GeoJSON dicts
	>>> for shaperec in r.iterShapeRecords():
	...     w.record(*shaperec.record)
	...     w.shape(shaperec.shape.__geo_interface__)

	>>> r.close()
	>>> w.close()


### Geometry and Record Balancing

Because every shape must have a corresponding record it is critical that the
number of records equals the number of shapes to create a valid shapefile. You
must take care to add records and shapes in the same order so that the record
data lines up with the geometry data. For example:


	>>> w = shapefile.Writer('tests/shapefiles/test/balancing', shapeType=shapefile.POINT)
	>>> w.field("field1", "C")
	>>> w.field("field2", "C")

	>>> w.record("row", "one")
	>>> w.point(1, 1)

	>>> w.record("row", "two")
	>>> w.point(2, 2)

To help prevent accidental misalignment PyShp has an "auto balance" feature to
make sure when you add either a shape or a record the two sides of the
equation line up. This way if you forget to update an entry the
shapefile will still be valid and handled correctly by most shapefile
software. Autobalancing is NOT turned on by default. To activate it set
the attribute autoBalance to 1 or True:


    >>> w.autoBalance = 1
	>>> w.record("row", "three")
	>>> w.record("row", "four")
	>>> w.point(4, 4)

	>>> w.recNum == w.shpNum
	True

You also have the option of manually calling the balance() method at any time
to ensure the other side is up to date. When balancing is used
null shapes are created on the geometry side or records
with a value of "NULL" for each field is created on the attribute side.
This gives you flexibility in how you build the shapefile.
You can create all of the shapes and then create all of the records or vice versa.


    >>> w.autoBalance = 0
	>>> w.record("row", "five")
	>>> w.record("row", "six")
	>>> w.record("row", "seven")
	>>> w.point(5, 5)
	>>> w.point(6, 6)
	>>> w.balance()

	>>> w.recNum == w.shpNum
	True

If you do not use the autoBalance() or balance() method and forget to manually
balance the geometry and attributes the shapefile will be viewed as corrupt by
most shapefile software.

### Writing .prj files
A .prj file, or projection file, is a simple text file that stores a shapefile's map projection and coordinate reference system to help mapping software properly locate the geometry on a map. If you don't have one, you may get confusing errors when you try and use the shapefile you created. The GIS software may complain that it doesn't know the shapefile's projection and refuse to accept it, it may assume the shapefile is the same projection as the rest of your GIS project and put it in the wrong place, or it might assume the coordinates are an offset in meters from latitude and longitude 0,0 which will put your data in the middle of the ocean near Africa. The text in the .prj file is a [Well-Known-Text (WKT) projection string](https://en.wikipedia.org/wiki/Well-known_text_representation_of_coordinate_reference_systems). Projection strings can be quite long so they are often referenced using numeric codes call EPSG codes. The .prj file must have the same base name as your shapefile. So for example if you have a shapefile named "myPoints.shp", the .prj file must be named "myPoints.prj".

If you're using the same projection over and over, the following is a simple way to create the .prj file assuming your base filename is stored in a variable called "filename":

```
	with open("{}.prj".format(filename), "w") as prj:
	    wkt = 'GEOGCS["WGS 84",'
	    wkt += 'DATUM["WGS_1984",'
	    wkt += 'SPHEROID["WGS 84",6378137,298.257223563]]'
	    wkt += ',PRIMEM["Greenwich",0],'
	    wkt += 'UNIT["degree",0.0174532925199433]]'
	    prj.write(wkt)
```

If you need to dynamically fetch WKT projection strings, you can use the pure Python [PyCRS](https://github.com/karimbahgat/PyCRS) module which has a number of useful features.

# Advanced Use

## Common Errors and Fixes

Below we list some commonly encountered errors and ways to fix them.

### Warnings and Logging

By default, PyShp chooses to be transparent and provide the user with logging information and warnings about non-critical issues when reading or writing shapefiles. This behavior is controlled by the module constant `VERBOSE` (which defaults to True). If you would rather suppress this information, you can simply set this to False:


	>>> shapefile.VERBOSE = False

All logging happens under the namespace `shapefile`. So another way to suppress all PyShp warnings would be to alter the logging behavior for that namespace:


	>>> import logging
	>>> logging.getLogger('shapefile').setLevel(logging.ERROR)

### Shapefile Encoding Errors

PyShp supports reading and writing shapefiles in any language or character encoding, and provides several options for decoding and encoding text.
Most shapefiles are written in UTF-8 encoding, PyShp's default encoding, so in most cases you don't have to specify the encoding.
#### Encoding errors
If you encounter an encoding error when reading a shapefile, this means the shapefile was likely written in a non-utf8 encoding.
For instance, when working with English language shapefiles, a common reason for encoding errors is that the shapefile was written in Latin-1 encoding.
#### Recommendation
*We recommend avoiding writing Shapefiles with unicode encoded as UTF-16 and UTF-32, especially UTF-16-LE (if at all possible).*
When using other encodings, especially UTF-32 or UTF-16, a whole host of other known (and unknown) unicode related issues can be encountered.  See ## Specialist Unicode Handling below for more details.

#### Non-utf8 encodings
For reading shapefiles in any non-utf8 encoding, such as Latin-1, just
supply the encoding option when creating the Reader class.


	>>> r = shapefile.Reader("tests/shapefiles/latin1.shp", encoding="latin1")
	>>> r.record(0) == [2, u'Ñandú']
	True

Once you have loaded the shapefile, you may choose to save it using another more supportive encoding such
as UTF-8. Assuming the new encoding supports the characters you are trying to write, reading it back in
should give you the same unicode string you started with.


	>>> w = shapefile.Writer("tests/shapefiles/test/latin_as_utf8.shp", encoding="utf8")
	>>> w.fields = r.data_fields
	>>> w.record(*r.record(0))
	>>> w.null()
	>>> r.close()
	>>> w.close()

	>>> r = shapefile.Reader("tests/shapefiles/test/latin_as_utf8.shp", encoding="utf8")
	>>> r.record(0) == [2, u'Ñandú']
	True
	>>> r.close()

If you supply the wrong encoding and the string is unable to be decoded, PyShp will by default raise an
exception.

#### Custom handling of encoding errors.
If however, on rare occasion, you are unable to find the correct encoding and want to ignore
or replace encoding errors, you can specify the "encodingErrors" to be used by the decode method. This
applies to both reading and writing.


	>>> r = shapefile.Reader("tests/shapefiles/latin1.shp", encoding="ascii", encodingErrors="replace")
	>>> r.record(0) == [2, u'�and�']
	True
	>>> r.close()

Valid values for encodingErrors are those supported by both `bytes.decode` and `str.encode` in the Python
version being used, e.g. 'strict', 'ignore' or 'replace'
in [CPython 3.10 - 3.15](https://docs.python.org/3/library/stdtypes.html#bytes.decode)
('xmlcharrefreplace' and 'backslashreplace' are only supported by
[`str.encode`](https://docs.python.org/3/library/stdtypes.html#str.encode)).

## Specialist Unicode handling.
### Summary
If at all possible use UTF-8.  Or at the very least avoid UTF-16 and UTF-32
### Background
Unicode is one of humanity's greatest achievements.  GIS applications support it within Shapefiles.
But most unicode encodings (e.g. UTF-8, UTF-16) assume
data will be stored in pure binary form, as bytes (8-bit octets).  The Shapefile spec however, defers to
a long lost dbf spec (the URL link to a former company's website is now dead) which like most other dbf
specifications, will require text to be stored as Ascii.
The fields are some known width, and Extended Ascii character sets (with 256 entries, not only the first
128 common to them all) are essentially one-to-one mappings to bytes - so this would not be a
problem in isolation.
### Padding bytes
Dbf field names are post padded with null bytes, and dbf text fields ("C" and "M") are post
padded with Ascii spaces (the byte 0x20).  Example shapefiles exist where text fields also end in numerous
null bytes, essentially also as padding.
#### Problem 1.
Encodings of some unicode strings may contain these exact padding bytes as part of their data (in particular
the first null byte is not necessarily a null terminator).

	>>> "囊萤映雪".encode("utf-16-be")
	b'V\xca\x84$f \x96\xea'

#### Problem 2.
Some unicode strings encode to byte sequences under some non-UTF-8 codecs, that contain and even
trail a null byte as part of their data.

	>>> "ABC".encode("utf-16-le")
	b'A\x00B\x00C\x00'

#### Problem 3.
Some unicode strings encode to byte sequences under some non-UTF-8 codecs, that
are entirely dbf padding bytes, e.g.:

	>>> '††††'.encode("utf-16-le")
	b'        '

#### Problem 4.
If encodings of even only moderately long unicode strings (especially the 10 byte field names) are truncated at byte
boundaries (i.e. not truncated correctly at one of the string's code-point boundaries), their data is corrupted, and
the encoding of the final code point whose bytes were chopped is corrupted.

	>>> try:
	...     "ÀÀÀÀ०".encode()[:10].decode()
	... except UnicodeDecodeError:
	...     print("Failed to decode")
	...
	Failed to decode

#### Problem 5.
Historically, PyShp has attempted to prettify dbf string data.  E.g. stripping whitespace.
In particular, ascii spaces (`b" "`) in a dbf name were transformed to underscores (`b"_"`) - but
crucially, only after encoding to bytes, whether the codec was ascii or not.  This can result in silent
changes to the user's data, and since version 3.1 PyShp no longer does this.

	>>> s = "囊萤映雪"
	>>> s2 = s.encode("utf-16-be").replace(b" ",b"_").decode("utf-16-be")
	>>> print(s2)
	囊萤晟雪
	>>> s == s2
	False

### PyShp's approach
The simplest, most robust solution to store arbitrary codec encodings as ascii bytes, is probably to encode those
encodings as Base64 (with an alphabet excluding dbf pad bytes), and then encode that Base64 string a third time as Ascii bytes.
PyShp tries to be a little easier to use than this.  The intention is to adhere to [Postel's Law](https://en.wikipedia.org/wiki/Robustness_principle) so hopefully PyShp is still fairly lenient when decoding and reading Shapefiles.  But either informative or
stricter, when the user attempts to encode or write potentially invalid text data.
#### UTF-8 and Single byte codecs
UTF-8 is backwards compatible with ascii, and so far (as we know), is only known to be affected by Problem 4.
PyShp a provides a faster 'happy' path for Writers and DbfWriters using "utf8" (the default), and when text
field values are known to have been encoded, each code point to a single byte.  Otherwise, a more robust
strategy is used, to handle the trickier codecs, to hopefully correctly encode data as far as possible,
otherwise to raise a warning or error.
#### Warnings
When possible data corruption is detected when reading or writing a Shapefile (or dbf file), by default
PyShp will raise a warning.  Supported situations are listed below under Decoding and Encoding.
#### Strict mode
If a Writer (or dbf version) is created with `strict=True` then an exception is raised instead of any of the above warnings
(hopefully before corrupt data can be written at all).
#### Decoding
 - PyShp first removes all padding bytes.  If decoding fails, those padding bytes are restored one by one to the data
 until decoding succeeds.  A warning is raised if any padding bytes were required, but an exception is not raised for this
 in strict mode (those pad bytes might just have been part of a valid encoding).
 - PyShp warns if there is a null character in a decoded string (but silently accepts null bytes in encoded strings).  This
   warning does not become an exception in strict mode (there might simply be null characters in the data).
#### Encoding
 - PyShp warns when trying to write data to a text field or field name that PyShp itself would not be able to decode correctly.
 - PyShp now truncates text fields the dbf field `size` or 10 byte limit for names, by if necessary, successively
truncating the actual string, one code point at a time, until the number of encoded bytes is less than or equal
to the maximum.  If truncation was necessary, a warning is raised.
 - When trying to write text data, that ends with code points that would encode
 to pad bytes (these would be lost on decoding, otherwise all fields stored as utf-16 under the limit will end
 in ††††††††††††...).
 - PyShp warns if a field name is written containing a null character (before encoding).  For users who wish to steer well clear of potential bugs.

## Reading Large Shapefiles

Despite being a lightweight library, PyShp is designed to be able to read shapefiles of any size, allowing you to work with hundreds of thousands or even millions
of records and complex geometries.

### Iterating through a shapefile

As an example, let's load this Natural Earth shapefile of more than 4000 global administrative boundary polygons:


	>>> sf = shapefile.Reader("https://archive.org/download/ne_10m_admin_1_states_provinces/ne_10m_admin_1_states_provinces.zip")

When first creating the Reader class, the library only reads the header information
and leaves the rest of the file contents alone. Once you call the records() and shapes()
methods however, it will attempt to read the entire file into memory at once.
For very large files this can result in MemoryError. So when working with large files
it is recommended to use instead the iterShapes(), iterRecords(), or iterShapeRecords()
methods instead. These iterate through the file contents one at a time, enabling you to loop
through them while keeping memory usage at a minimum.


	>>> for shape in sf.iterShapes():
	...     # do something here
	...     pass

	>>> for rec in sf.iterRecords():
	...     # do something here
	...     pass

	>>> for shapeRec in sf.iterShapeRecords():
	...     # do something here
	...     pass

	>>> for shapeRec in sf: # same as iterShapeRecords()
	...     # do something here
	...     pass

### Limiting which fields to read

By default when reading the attribute records of a shapefile, pyshp unpacks and returns the data for all of the dbf fields, regardless of whether you actually need that data or not. To limit which field data is unpacked when reading each record and speed up processing time, you can specify the `fields` argument to any of the methods involving record data. Note that the order of the specified fields does not matter, the resulting records will list the specified field values in the order that they appear in the original dbf file. For instance, if we are only interested in the country and name of each admin unit, the following is a more efficient way of iterating through the file:


	>>> fields = ["geonunit", "name"]
	>>> for rec in sf.iterRecords(fields=fields):
	... 	# do something
	... 	pass
	>>> rec
	Record #4595: ['Birgu', 'Malta']

### Attribute filtering

In many cases, we aren't interested in all entries of a shapefile, but rather only want to retrieve a small subset of records by filtering on some attribute. To avoid wasting time reading records and shapes that we don't need, we can start by iterating only the records and fields of interest, check if the record matches some condition as a way to filter the data, and finally load the full record and shape geometry for those that meet the condition:


	>>> filter_field = "geonunit"
	>>> filter_value = "Eritrea"
	>>> for rec in sf.iterRecords(fields=[filter_field]):
	...     if rec[filter_field] == filter_value:
	... 		# load full record and shape
	... 		shapeRec = sf.shapeRecord(rec.oid)
	... 		shapeRec.record["name"]
	'Debubawi Keyih Bahri'
	'Debub'
	'Semenawi Keyih Bahri'
	'Gash Barka'
	'Maekel'
	'Anseba'

Selectively reading only the necessary data in this way is particularly useful for efficiently processing a limited subset of data from very large files or when looping through a large number of files, especially if they contain large attribute tables or complex shape geometries.

### Spatial filtering

Another common use-case is that we only want to read those records that are located in some region of interest. Because the shapefile stores the bounding box of each shape separately from the geometry data, it's possible to quickly retrieve all shapes that might overlap a given bounding box region without having to load the full shape geometry data for every shape. This can be done by specifying the `bbox` argument to the shapes, iterShapes, or iterShapeRecords methods:


	>>> bbox = [36.423, 12.360, 43.123, 18.004] # ca bbox of Eritrea
	>>> fields = ["geonunit","name"]
	>>> for shapeRec in sf.iterShapeRecords(bbox=bbox, fields=fields):
	... 	shapeRec.record
	Record #368: ['Afar', 'Ethiopia']
	Record #369: ['Tadjourah', 'Djibouti']
	Record #375: ['Obock', 'Djibouti']
	Record #376: ['Debubawi Keyih Bahri', 'Eritrea']
	Record #1106: ['Amhara', 'Ethiopia']
	Record #1107: ['Gedarif', 'Sudan']
	Record #1108: ['Tigray', 'Ethiopia']
	Record #1414: ['Sa`dah', 'Yemen']
	Record #1415: ['`Asir', 'Saudi Arabia']
	Record #1416: ['Hajjah', 'Yemen']
	Record #1417: ['Jizan', 'Saudi Arabia']
	Record #1598: ['Debub', 'Eritrea']
	Record #1599: ['Red Sea', 'Sudan']
	Record #1600: ['Semenawi Keyih Bahri', 'Eritrea']
	Record #1601: ['Gash Barka', 'Eritrea']
	Record #1602: ['Kassala', 'Sudan']
	Record #1603: ['Maekel', 'Eritrea']
	Record #2037: ['Al Hudaydah', 'Yemen']
	Record #3741: ['Anseba', 'Eritrea']

This functionality means that shapefiles can be used as a bare-bones spatially indexed database, with very fast bounding box queries for even the largest of shapefiles. Note that, as with all spatial indexing, this method does not guarantee that the *geometries* of the resulting matches overlap the queried region, only that their *bounding boxes* overlap.



## Writing large shapefiles

Similar to the Reader class, the shapefile Writer class uses a streaming approach to keep memory
usage at a minimum and allow writing shapefiles of arbitrarily large sizes. The library takes care of this under-the-hood by immediately
writing each geometry and record to disk the moment they
are added using shape() or record(). Once the writer is closed, exited, or garbage
collected, the final header information is calculated and written to the beginning of
the file.

### Merging multiple shapefiles

This means that it's possible to merge hundreds or thousands of shapefiles, as
long as you iterate through the source files to avoid loading everything into
memory. The following example copies the contents of a shapefile to a new file 10 times:

	>>> # create writer
	>>> w = shapefile.Writer('tests/shapefiles/test/merge')

	>>> # copy over fields from the reader
	>>> r = shapefile.Reader("tests/shapefiles/blockgroups")
	>>> for field in r.data_fields:
	...     w.field(*field)

	>>> # copy the shapefile to writer 10 times
	>>> repeat = 10
	>>> for i in range(repeat):
	...     r = shapefile.Reader("tests/shapefiles/blockgroups")
	...     for shapeRec in r.iterShapeRecords():
	...         w.record(*shapeRec.record)
	...         w.shape(shapeRec.shape)

	>>> # check that the written file is 10 times longer
	>>> len(w) == len(r) * 10
	True

	>>> # close the writer
	>>> w.close()

In this trivial example, we knew that all files had the exact same field names, ordering, and types. In other scenarios, you will have to additionally make sure that all shapefiles have the exact same fields in the same order, and that they all contain the same geometry type.

### Editing shapefiles

If you need to edit a shapefile you would have to read the
file one record at a time, modify or filter the contents, and write it back out. For instance, to create a copy of a shapefile that only keeps a subset of relevant fields:

	>>> # create writer
	>>> w = shapefile.Writer('tests/shapefiles/test/edit')

	>>> # define which fields to keep
	>>> keep_fields = ['BKG_KEY', 'MEDIANRENT']

	>>> # copy over the relevant fields from the reader
	>>> r = shapefile.Reader("tests/shapefiles/blockgroups")
	>>> for field in r.data_fields:
	...     if field[0] in keep_fields:
	...         w.field(*field)

	>>> # write only the relevant attribute values
	>>> for shapeRec in r.iterShapeRecords(fields=keep_fields):
	...     w.record(*shapeRec.record)
	...     w.shape(shapeRec.shape)

	>>> # close writer
	>>> w.close()

## 3D and Other Geometry Types

Most shapefiles store conventional 2D points, lines, or polygons. But the shapefile format is also capable
of storing various other types of geometries as well, including complex 3D surfaces and objects.

### Shapefiles with measurement (M) values

Measured shape types are shapes that include a measurement value at each vertex, for instance
speed measurements from a GPS device. Shapes with measurement (M) values are added with the following
methods: "pointm", "multipointm", "linem", and "polygonm". The M-values are specified by adding a
third M value to each XY coordinate. Missing or unobserved M-values are specified with a None value,
or by simply omitting the third M-coordinate.


	>>> w = shapefile.Writer('tests/shapefiles/test/linem')
	>>> w.field('name', 'C')

	>>> w.linem([
	...			[[1,5,0],[5,5],[5,1,3],[3,3,None],[1,1,0]], # line with one omitted and one missing M-value
	...			[[3,2],[2,6]] # line without any M-values
	...			])

	>>> w.record('linem1')

	>>> w.close()

Shapefiles containing M-values can be examined in several ways:

	>>> r = shapefile.Reader('tests/shapefiles/test/linem')

	>>> r.mbox # the lower and upper bound of M-values in the shapefile
	MBox(mmin=0.0, mmax=3.0)

	>>> r.shape(0).m # flat list of M-values
	[0.0, None, 3.0, None, 0.0, None, None]

	>>> r.close()


### Shapefiles with elevation (Z) values

Elevation shape types are shapes that include an elevation value at each vertex, for instance elevation from a GPS device.
Shapes with elevation (Z) values are added with the following methods: "pointz", "multipointz", "linez", and "polyz".
The Z-values are specified by adding a third Z value to each XY coordinate. Z-values do not support the concept of missing data,
but if you omit the third Z-coordinate it will default to 0. Note that Z-type shapes also support measurement (M) values added
as a fourth M-coordinate. This too is optional.


	>>> w = shapefile.Writer('tests/shapefiles/test/linez')
	>>> w.field('name', 'C')

	>>> w.linez([
	...			[[1,5,18],[5,5,20],[5,1,22],[3,3],[1,1]], # line with some omitted Z-values
	...			[[3,2],[2,6]], # line without any Z-values
	...			[[3,2,15,0],[2,6,13,3],[1,9,14,2]] # line with both Z- and M-values
	...			])

	>>> w.record('linez1')

	>>> w.close()

To examine a Z-type shapefile you can do:

	>>> r = shapefile.Reader('tests/shapefiles/test/linez')

	>>> r.zbox # the lower and upper bound of Z-values in the shapefile
	ZBox(zmin=0.0, zmax=22.0)

	>>> r.shape(0).z # flat list of Z-values
	[18.0, 20.0, 22.0, 0.0, 0.0, 0.0, 0.0, 15.0, 13.0, 14.0]

	>>> r.shape(0).points_3D # list of 3D coordinates incorporating the Z-values
	[(1.0, 5.0, 18.0), (5.0, 5.0, 20.0), (5.0, 1.0, 22.0), (3.0, 3.0, 0.0), (1.0, 1.0, 0.0), (3.0, 2.0, 0.0), (2.0, 6.0, 0.0), (3.0, 2.0, 15.0), (2.0, 6.0, 13.0), (1.0, 9.0, 14.0)]

	>>> r.close()

### 3D MultiPatch Shapefiles

Multipatch shapes are useful for storing composite 3-Dimensional objects.
A MultiPatch shape represents a 3D object made up of one or more surface parts.
Each surface in "parts" is defined by a list of XYZM values (Z and M values optional), and its corresponding type is
given in the "partTypes" argument. The part type decides how the coordinate sequence is to be interpreted, and can be one
of the following module constants: TRIANGLE_STRIP, TRIANGLE_FAN, OUTER_RING, INNER_RING, FIRST_RING, or RING.
For instance, a TRIANGLE_STRIP may be used to represent the walls of a building, combined with a TRIANGLE_FAN to represent
its roof:

	>>> from shapefile import TRIANGLE_STRIP, TRIANGLE_FAN

	>>> w = shapefile.Writer('tests/shapefiles/test/multipatch')
	>>> w.field('name', 'C')

	>>> w.multipatch([
	...				 [[0,0,0],[0,0,3],[5,0,0],[5,0,3],[5,5,0],[5,5,3],[0,5,0],[0,5,3],[0,0,0],[0,0,3]], # TRIANGLE_STRIP for house walls
	...				 [[2.5,2.5,5],[0,0,3],[5,0,3],[5,5,3],[0,5,3],[0,0,3]], # TRIANGLE_FAN for pointed house roof
	...				 ],
	...				 partTypes=[TRIANGLE_STRIP, TRIANGLE_FAN]) # one type for each part

	>>> w.record('house1')

	>>> w.close()

For an introduction to the various multipatch part types and examples of how to create 3D MultiPatch objects see [this
ESRI White Paper](http://downloads.esri.com/support/whitepapers/ao_/J9749_MultiPatch_Geometry_Type.pdf).



# Testing

The testing framework is pytest, and the tests are located in ./tests.
This includes an extensive set of unit tests of the various pyshp features in ./tests/test_shapefile.py,
and tests against various input data.
In the same folder as README.md and pyproject.toml, from the command line run:

```shell
python -m pytest
```

Additionally, all the code and examples located in this file, README.md,
is tested and verified with the builtin doctest framework.
A special doctest runner will run the doctests, with test artefacts confined to a
a temporary directory, and optionally switching the remote URLs for localhost:

```shell
python tests/run_doctests.py
```


## Network tests

Some of the tests and doctests, are intended to test reading shapefiles from
remote servers, which requires internet connectivity.  The pytest tests are marked "network".
For rapid iteration, in CI, or when developing in offline testing environments, these
tests can be dealt with in two ways:
 i) by skipping the network tests via :
```shell
pytest -m "not network"
```
or the doctests via:
```shell
python tests/run_doctests.py -m "not network"
```
or ii) by cloning a repo of the files they download, serving these on localhost in a separate process,
and running the network tests with the environment variable REPLACE_REMOTE_URLS_WITH_LOCALHOST to `yes`:
Setup a local file server (*):
```
git clone http://github.com/JamesParrott/PyShp_test_shapefile
cd PyShp_test_shapefile
python -m http.server 8000
```
and then:
```bash
REPLACE_REMOTE_URLS_WITH_LOCALHOST=yes && pytest
```
or the doctests via:
```bash
REPLACE_REMOTE_URLS_WITH_LOCALHOST=yes && python tests/run_doctests.py
```
The network tests alone can also be run (without also running all the tests that don't
make network requests) using: `pytest -m network` (or the doctests using: `python tests/run_doctests.py -m network`).



# Contributors

```
Atle Frenvik Sveen
Bas Couwenberg
Ben Beasley
Casey Meisenzahl
Charles Arnold
David A. Riggs
davidh-ssec
Edward Kawas
Evan Heidtmann
ezcitron
Felix Oesterle
fiveham
Fizza Hussain
geospatialpython
Hannes
Ignacio Martinez Vazquez
James Parrott
Jason Moujaes
Jonty Wareing
Karim Bahgat
karanrn
Kurt Schwehr
Kyle Kelley
Lionel Guez
Louis Tiao
Lun (lunnuyenhi-dev)
Marcin Cuprjak
mcuprjak
Micah Cochran
Michael Davis
Michal Čihař
Mike Toews
Miroslav Šedivý
Muxammadqodir Maxmudov (@mrxmaxmudov)
Nilo
pakoun
Paula Spannring
Paulo Ernesto
Raynor Vliegendhart
Razzi Abuissa
RosBer97
Ross Rogers
Ryan Brideau
Thomas Beierlein
Thomas Chaigneau
Tim Gates
Tobias Megies
Tommi Penttinen
Uli Köhler
Vsevolod Novikov
Zac Miller
```

# Older version changes

## 3.1.13
### Bug fix
 - Fix bug in DbfWriter reserving unnecessary space for headers, making small .dbf files corrupt

## 3.1.12
### Small breaking changes
 - DbfReader.deletion_flags_gen and find_deletion_flagged_records are replaced by the new
   methods/properties: undeleted_record, nth_undeleted_rec_index
   cache_all_deletion_flags, get_num_deleted_records, and undeleted_records_indices.
 - When Records with deletion flags are skipped by Reader.iterShapeRecords (without a bbox), the
   corresponding shape is now skipped too.  The only known creator of shapefiles with deleted records
   is GDAL.  When GDAL sets the deletion flag, it interprets it as applying to the shape too.  And by
   default it repacks the whole shapefile with such deleted records and shapes removed anyway. So it
   is thought this behaviour is a longstanding bug.  (it would be reasonable to restore skipping records
   but not shapes, with an opt in, or by default if the following conditions being met prove a-priori
   that doing so would balance the shapefile: i) the .shx file is present, ii) the user has scanned
   the .dbf file records' del flags, iii) num records  - num records with their deletion flags marked == num shapes).

## 3.1.11
### Feature/bug fix
 - ShpReader warns if last shape-record's content length extends beyond the .shp's EOF
 - ShpReader.strict mode.  If set, .shx shape content lengths (or any specified) are
   required to match those of the .shp & not go beyond .shp EOF.  `record_number`s are also read.
### Deprecations
 - Python 3.9 dropped
### Code quality
 - Typos and spelling mistakes fixed.  Codespell now run in pre-commit (& CI).

## 3.1.10
### Features
 - DbfReader and ShxReader can analyse deleted records and lazily deleted shapes, respectively
### Docs
 - Added license, and PyPi version + downloads status badges (@fizzahussain)
### Testing
 - Test fewer Python versions on MacOS due to low runner availability (highest and lowest supported CPythons only)

## 3.1.9
### Bug fix
 - Write EOF byte after .dbf file body, but only logger.info it if it's missing (PyShp has never written them until now).  Raises if strict=True.

## 3.1.8
### Internal code improvements
 - Avoid unnecessary seeks in Reader.iterShapeRecords with a bbox.
 - Removed lots of deletion field checks (prefer dbfReader.data_fields).
 - Replace two while loops with simpler alternatives.

## 3.1.7
### Bug fix
 - Non-positive .shp record lengths (@lunnuyenhi-dev) and mismatched shape types now raise CorruptShpShapeRecord instead of hanging forever, raising a KeyError, or passing silently.

## 3.1.6
### Feature
 - Encodings can now be read from .cpg files (and optionally written to them).

## 3.1.5
### Bug fix
 - Fixed another bug causing dates before the year 1000 to be encoded as less than 8 chars under "%Y%m%d (found by [Thomas Beierlein](https://github.com/GeospatialPython/pyshp/issues/435))

## 3.1.4
### Bug fix
 - Fix bug causing dates supplied as length 8 strings of digits to be encoded by the custom encoding, not ascii.

### Testing
 - Test other codecs (ascii and UTF-8, UTF-16 & UTF-32 so far).
 - Test all available codecs in CI (92 of them).

## 3.1.3
 - Restore faster text writing paths for single-byte Ascii encodings, and Utf-8.

## 3.1.2
 - Raise error in strict mode when creating field with a name, or writing strings, that ends with whole code points
 that whose encoding is pad bytes.

## 3.1.1
### Unicode support made even more robust and yet another encoding bug fixed!
 - When reading, only use minimum number of pad bytes to decode text successfully (fixes issue 423).
 - When writing, warn (or raise in strict mode) if the text's encoding ends in pad bytes.

## 3.1.0
### Unicode support made more robust and encoding bugs fixed
 - Truncation of field names and text fields now respects unicode code point boundaries (fixes issues -
   416 and 148).
 - Warnings raised if truncation, or replacing b" " with b"_" would corrupt encoded field names, -
   both if they would either be undecodable, or would silently decode to incorrect data (warns users
   if issue 421 applies).
 - Correctly truncated field names are now stored in field instances, as would actually be seen in the file.
 - New strict mode.  Writer(strict=True) raises errors or refuse to create fields and text records with data that -
   would be truncated or cannot be correctly decoded back again by PyShp, exactly as given by the user.
 - In strict mode, ascii spaces in encoded names are no longer replaced by ascii underscores at all
   (work around to avoid corrupting unicode field names - provides opt-in fix for issue 421).
 - BREAKING. When reading .dbf files, Trailing ascii spaces in text fields before a null terminator char (in the  -
   decoded string) is now removed (i.e. instead of .strip().rstrip('\x00') we now do: .rstrip("\x00").rstrip(" ")).
 - BREAKING. Enclosing Whitespace other than trailing ascii spaces (0x20) after null chars in text fields is now -
   preserved, when reading .dbf files (fixes issue 418 - James feels this was a bug.  Let him know if you think otherwise).
 - BREAKING Trailing null chars other than null terminators & null padding bytes, followed by whitespace other than
   ascii spaces, are now preserved.
 - Writing dbf records is now atomic.

### ShpWriter.shape API Tweak (small breaking change).
 - Make ShpWriter.shape return shape length in bytes (the
   same as for offset) not in 16 bit words.
### Testing
 - Include NullShapes in shp round trip test.
 - En/decoding of Dbf files and Fields round trips correctly.


## 3.0.13
### Bug fix
 - Fix bug when reading empty shp files.
### Testing
 - Add round trip tests for Multipatch and shp files (both passed).

## 3.0.12
### Data consistency
 - Add Shape.points_2D and Shape.points_3D properties - lists of guaranteed length tuples (2 and 3 respectively).

### Testing
 - Round trip property-based tests for Polylines and Polygons (both pass).

## 3.0.11
### Edge case handling
 - Raise ShapefileException i) when creating Non-null Shapes without (or with empty) points
   and ii) when creating Null Shapes with non-empty points.
 - Ensure Shape.z and Shape.partTypes are _Arrays.
 - Make Shape stricter about its args, e.g. only points or lines, only one point for Points.

### Bug fixes
 - Multipoints with only a single point, now have their bbox calculated.

### Testing
 - Round trip property-based tests for Multipoints (passes).

## 3.0.10
### Bug fix
 - Convert directly supplied m values to None if they are strictly below ISDATA_LOWER_BOUND (-1e38).
### Testing
 - Move tests into ./tests.
 - Remove doctest runner from user land.
 - Add round trip property tests for Point and PointM using hypothesis.

## 3.0.9
### Testing
 - Try to make tests not rely on downloads from Github repo URLs, to avoid 404s & 426s due to rate limits.

### Testability / separation of concerns:
 - Separate shx and shp only methods into new ShpWriter, ShxWriter, ShpReader, and ShxReader classes
(instances of each pair is owned by the regular Shapefile Writer and Reader classes respectively).


### Bug fixes
 - Remove ambiguity in API (BREAKING CHANGE). Reader and Writer now both raise TypeError
    when passed a supported Shapefile target
	as the positional-only, non-keyword arg, but also passed kwargs for shp, dbf or shx (instead
	of silently dropping or overwriting those kwargs, with the user being none the wiser).
 - Bug fix (BREAKING CHANGE).  Reader and Writer now raise TypeError instead of continuing silently
   as if given no args (e.g. in anticipation of a subsequent call to Reader.load), when passed an unsupported
	truthy Python object (not a str or a Path) as its first arg (the positional-only, non-keyword arg).

 - BREAKING CHANGE. Correct NODATA lower threshold to -1e38 (as per [spec](https://www.esri.com/content/dam/esrisites/sitecore-archive/Files/Pdfs/library/whitepapers/pdfs/shapefile.pdf) 2, Numeric Types). This is 10% of
 PyShp's previous threshold -10e38, so it is possible large negative values x (-1e39 < x < -1e38 will now be NODATA.


### Security
 - Add python_version >= 3.10 to pre-commit dev & lint groups' 'dependency' (due to CVE in filelock 3.19).

## 3.0.8

### Testability / separation of concerns.
 - Separate dbf only writing methods into a new dbfWriter class (an instance of which is owned by the regular Shapefile Writer class).

## 3.0.7

### Testability / separation of concerns.
 - Separate dbf only reading methods into a new dbfReader class (an instance of which is owned by the regular Shapefile Reader class).


## 3.0.6

### URL Downloading
 - Unify tempfile creation and shapefile download logic.
 - Check "Content-Type" header and sniff initial bytes
   of response in order to possibly reject html responses, before parsing as a shapefile, to give a more useful error to users.
 - Special case shapefiles hosted in Github repos to suggest appending the query string `?raw=true`.

### Testing:
 - Add shapefile from Open Natual Hazard Modelling ([Paula Spannring](https://github.com/PaulaSp3)
   and [Felix Oesterle, Austrian Research Centre for Forests](https://orcid.org/0000-0002-7772-6884)).

## 3.0.5

### Project structure:
 - Use dependency groups for dev and test instead of optional-dependencies in pyproject.toml ([Mike Toews](https://github.com/mwtoews))


## 3.0.4

### Type checking
 - Fix pyshp-stubs, and add test to it.  Remove all actual stubs from it, and replace with empty "shapefile-stubs/py.typed".  Closes Issue 382 (https://github.com/GeospatialPython/pyshp/issues/382) and discussion 371 (https://github.com/GeospatialPython/pyshp/discussions/371).  Bug originally found by Thomas Beierlein (https://github.com/GeospatialPython/pyshp/issues/367)


## 3.0.3

### Type checking
- Add optional dependency, "stubs", containing the package "pyshp-stubs" generated with stubgen (to avoid
including py.typed, and no longer being a single file project).

### Bug fix
- Prevented UnboundLocalError when reading non-single point M and Z type Shapefiles (@ekawas-vrify).

### Testing.
- Test PyShp on the Python 3.14 official release (officially released this week, no longer in beta).

## 3.0.2

### .post1
- Update version at the top of this Readme file (to make what PyPi users see consistent with the changelog and __version__).

### .post0
- Re-release to trigger the deploy job to publish PyShp to Pypi

### Bug fix
- Deleted py.typed (probably temporarily).  Including the py.typed marker file with a single file package caused type checkers to type check all other libraries installed in the same directory (whether they're typed or not, enforcing type checking for all the adjacent dirs libraries, regardless of the user's intentions for the type checker) (pointed out by @dl1jbe - thanks Thomas).  Discussions will be started about a longer term fix, possibly e.g. possibly refactoring to a package, and restoring py.typed.

### Code quality:
- Ruff check's UP rule added (mimics PyUpgrade) (@mwtoews).


## 3.0.1

### Improvements
- Reader(shp=, dbf=, shx=) now support pathlib.Paths, and any pathlike object (@mwtoews).
### Bug fixes
- PyShp 3 no longer modifies the global doctest module (@JamesParrott).
### Code quality
- isort replaced by Ruff check's I rule (@mwtoews).
- mypy --strict used in CI (@JamesParrott).
- LICENSE.TXT re-encoded in UTF-8 (@musicinmybrain).

## 3.0.0

### Breaking Changes:
- Python 2 and Python 3.8 support dropped.
- Field info tuple is now a namedtuple (Field) instead of a list.
- Field type codes are now FieldType 'enum' members.
- bbox, mbox and zbox attributes are all new Namedtuples.
- Writer does not mutate Shapes.
- New custom subclasses for each shape type: Null, Multipatch, Point, Polyline,
  Multipoint, and Polygon, plus the latter 4's M and Z variants (Reader and
  Writer are still compatible with their base class, Shape, as before).
- Shape sub classes are creatable from, and serializable to bytes streams,
  as per the shapefile spec.

### Improvements:
- Speeded up writing shapefiles by up to another ~27% (on top of the recent ~39% improvement in 2.4.1).

### Code quality
- Statically typed, and checked with Mypy
- Checked with Ruff.
- f-strings
- Remove Python 2 specific functions.
- Run doctests against wheels.
- Testing of wheels before publishing them
- pyproject.toml src layout
- Slow test marked.

## 2.4.1

###	Improvements:
- Speed up writing shapefiles by up to ~39%.  Combined for loops of calls to f.write(pack(...)), into single calls.

### Breaking Change.  Support for Python 2 and Pythons <= 3.8 to be dropped.
- PyShp 2.4.1 is the latest (and likely last) version of PyShp to support Python 2.7 and Pythons <= 3.8.
These CPython versions have reached [end of life](https://devguide.python.org/versions/#versions).
- Future development will focus on PyShp v3.0.0 onwards (currently intended to supporting Pythons >= 3.9).
- This will not break any projects, as pip and other package managers should not install PyShp 3.0.0
(after its release) in unsupported Pythons.  But we no longer promise such projects will get PyShp's latest
bug fixes and features.
- If this negatively impacts your project, all feedback about this decision is welcome
on our [the discussion page](https://github.com/GeospatialPython/pyshp/discussions/290).

## 2.4.0

### New Features:
- Reader.iterRecords now allows start and stop to be specified, to lookup smaller ranges of records.
- Equality comparisons between Records now also require the fields to be the same (and in the same order).

### Development:
- Code quality tools (Ruff format) run on PyShp
- Network, non-network, or all doctests selectable via command line args
- Network tests made runnable on localhost.

## 2.3.1

### Bug fixes:

- Fix recently introduced issue where Reader/Writer closes file-like objects provided by user (#244)

## 2.3.0

### New Features:

- Added support for pathlib and path-like shapefile filepaths (@mwtoews).
- Allow reading individual file extensions via filepaths.

### Improvements:

- Simplified setup and deployment (@mwtoews)
- Faster shape access when missing shx file
- Switch to named logger (see #240)

### Bug fixes:

- More robust handling of corrupt shapefiles (fixes #235)
- Fix errors when writing to individual file-handles (fixes #237)
- Revert previous decision to enforce geojson output ring orientation (detailed explanation at https://github.com/SciTools/cartopy/issues/2012)
- Fix test issues in environments without network access (@sebastic, @musicinmybrain).

## 2.2.0

### New Features:

- Read shapefiles directly from zipfiles.
- Read shapefiles directly from urls.
- Allow fast extraction of only a subset of dbf fields through a `fields` arg.
- Allow fast filtering which shapes to read from the file through a `bbox` arg.

### Improvements:

- More examples and restructuring of README.
- More informative Shape to geojson warnings (see #219).
- Add shapefile.VERBOSE flag to control warnings verbosity (default True).
- Shape object information when calling repr().
- Faster ring orientation checks, enforce geojson output ring orientation.

### Bug fixes:

- Remove null-padding at end of some record character fields.
- Fix dbf writing error when the number of record list or dict entries didn't match the number of fields.
- Handle rare garbage collection issue after deepcopy (https://github.com/mattijn/topojson/issues/120)
- Fix bug where records and shapes would be assigned incorrect record number (@karanrn)
- Fix typos in docs (@timgates)

## 2.1.3

### Bug fixes:

- Fix recent bug in geojson hole-in-polygon checking (see #205)
- Misc fixes to allow geo interface dump to json (eg dates as strings)
- Handle additional dbf date null values, and return faulty dates as unicode (see #187)
- Add writer target typecheck
- Fix bugs to allow reading shp/shx/dbf separately
- Allow delayed shapefile loading by passing no args
- Fix error with writing empty z/m shapefile (@mcuprjak)
- Fix signed_area() so ignores z/m coords
- Enforce writing the 11th field name character as null-terminator (only first 10 are used)
- Minor README fixes
- Added more tests

## 2.1.2

### Bug fixes:

- Fix issue where warnings.simplefilter('always') changes global warning behavior [see #203]

## 2.1.1

### Improvements:

- Handle shapes with no coords and represent as geojson with no coords (GeoJSON null-equivalent)
- Expand testing to Python 3.6, 3.7, 3.8 and PyPy; drop 3.3 and 3.4 [@mwtoews]
- Added pytest testing [@jmoujaes]

### Bug fixes:

- Fix incorrect geo interface handling of multipolygons with complex exterior-hole relations [see #202]
- Enforce shapefile requirement of at least one field, to avoid writing invalid shapefiles [@Jonty]
- Fix Reader geo interface including DeletionFlag field in feature properties [@nnseva]
- Fix polygons not being auto closed, which was accidentally dropped
- Fix error for null geometries in feature geojson
- Misc docstring cleanup [@fiveham]

## 2.1.0

### New Features:

- Added back read/write support for unicode field names.
- Improved Record representation
- More support for geojson on Reader, ShapeRecord, ShapeRecords, and shapes()

### Bug fixes:

- Fixed error when reading optional m-values
- Fixed Record attribute autocomplete in Python 3
- Misc readme cleanup

## 2.0.0

The newest version of PyShp, version 2.0 introduced some major new improvements.
A great thanks to all who have contributed code and raised issues, and for everyone's
patience and understanding during the transition period.
Some of the new changes are incompatible with previous versions.
Users of the previous version 1.x should therefore take note of the following changes
(Note: Some contributor attributions may be missing):

### Major Changes:

- Full support for unicode text, with custom encoding, and exception handling.
  - Means that the Reader returns unicode, and the Writer accepts unicode.
- PyShp has been simplified to a pure input-output library using the Reader and Writer classes, dropping the Editor class.
- Switched to a new streaming approach when writing files, keeping memory-usage at a minimum:
  - Specify filepath/destination and text encoding when creating the Writer.
  - The file is written incrementally with each call to shape/record.
  - Adding shapes is now done using dedicated methods for each shapetype.
- Reading shapefiles is now more convenient:
  - Shapefiles can be opened using the context manager, and files are properly closed.
  - Shapefiles can be iterated, have a length, and supports the geo interface.
  - New ways of inspecting shapefile metadata by printing. [@megies]
  - More convenient accessing of Record values as attributes. [@philippkraft]
  - More convenient shape type name checking. [@megies]
- Add more support and documentation for MultiPatch 3D shapes.
- The Reader "elevation" and "measure" attributes now renamed "zbox" and "mbox", to make it clear they refer to the min/max values.
- Better documentation of previously unclear aspects, such as field types.

### Important Fixes:

- More reliable/robust:
  - Fixed shapefile bbox error for empty or point type shapefiles. [@mcuprjak]
  - Reading and writing Z and M type shapes is now more robust, fixing many errors, and has been added to the documentation. [@ShinNoNoir]
  - Improved parsing of field value types, fixed errors and made more flexible.
  - Fixed bug when writing shapefiles with datefield and date values earlier than 1900 [@megies]
- Fix some geo interface errors, including checking polygon directions.
- Bug fixes for reading from case sensitive file names, individual files separately, and from file-like objects. [@gastoneb, @kb003308, @erickskb]
- Enforce maximum field limit. [@mwtoews]
