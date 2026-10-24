"""Bounded ZIP validation without extracting or executing archive contents."""
from pathlib import PurePosixPath
import stat
import zipfile


def zip_members(archive, expanded_max, member_max=1000):
    members = archive.infolist()
    if not members or len(members) > member_max:
        raise ValueError('ZIP member count outside budget')
    names = set()
    size = 0
    for info in members:
        path = PurePosixPath(info.filename)
        if (not info.filename or path.is_absolute() or '..' in path.parts
                or '\\' in info.filename or ':' in info.filename
                or info.filename in names or info.flag_bits & 1
                or stat.S_ISLNK(info.external_attr >> 16)):
            raise ValueError('unsafe, encrypted or duplicate ZIP member')
        names.add(info.filename)
        size += info.file_size
        if size > expanded_max:
            raise ValueError('expanded ZIP budget exceeded')
    return members


def validate_zip(path, expanded_max):
    """Read every member to its CRC boundary; never materialize filesystem paths."""
    try:
        with zipfile.ZipFile(path) as archive:
            members = zip_members(archive, expanded_max)
            actual = 0
            for info in members:
                count = 0
                with archive.open(info) as stream:
                    while block := stream.read(1024 * 1024):
                        actual += len(block)
                        count += len(block)
                        if actual > expanded_max or count > info.file_size:
                            raise ValueError('expanded ZIP budget exceeded')
                if count != info.file_size:
                    raise ValueError('truncated ZIP member')
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError) as exc:
        raise ValueError('invalid or unsupported ZIP container') from exc
