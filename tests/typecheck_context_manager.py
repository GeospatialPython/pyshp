from shapefile import DbfWriter, Reader, Writer


def writer_context(writer: Writer) -> Writer:
    with writer as entered:
        return entered


def reader_context(reader: Reader) -> Reader:
    with reader as entered:
        return entered


def dbf_writer_context(writer: DbfWriter) -> DbfWriter:
    with writer as entered:
        return entered
