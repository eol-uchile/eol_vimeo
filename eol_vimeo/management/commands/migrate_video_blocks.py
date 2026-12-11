"""
Remove the edx_video_id field from video blocks linked to an EolVimeo object, so they stop resolving their sources through edxval and use the html5_sources field:
    python manage.py cms --settings=prod.production migrate_video_blocks --dry_run
    python manage.py cms --settings=prod.production migrate_video_blocks
"""
# Python Standard Libraries
import copy
import os
import re
import sys

# Installed packages (via pip)
from django.core.management.base import BaseCommand
from opaque_keys.edx.keys import CourseKey

# Edx dependencies
from xmodule.modulestore.django import modulestore
from xmodule.modulestore import ModuleStoreEnum
from xmodule.modulestore.split_mongo.mongo_connection import structure_to_mongo, CourseStructureCache

# Internal project dependencies
from eol_vimeo.models import EolVimeoVideo

# Flush immediately
os.environ["PYTHONUNBUFFERED"] = "1"
sys.stdout = os.fdopen(sys.stdout.fileno(), 'w', 1)
sys.stderr = os.fdopen(sys.stderr.fileno(), 'w', 1)

def check_vimeo_url(url):
    vimeo_id_re = re.compile(r"^https:\/\/player\.vimeo\.com\/external\/(\d+)\.m3u8")
    m = vimeo_id_re.search(url)
    return bool(m.group(1))

class Command(BaseCommand):
    help = 'Remove edx_video_id from video blocks linked to EolVimeo objects'

    def add_arguments(self, parser):
        parser.add_argument('--dry_run', action='store_true')

    def handle(self, *args, **options):
        dry_run = options['dry_run']

        mode = 'DRY RUN' if dry_run else 'REAL EXECUTION'
        sys.stdout.write("=== migrate_video_blocks [{}] ===\n".format(mode))

        # split_draft store
        split_store = modulestore()._verify_modulestore_support(None, "get_course_summaries")
        sys.stdout.write("split_store="+split_store.__str__()+"\n")
        # Get all courses
        for c in split_store.get_course_summaries():
            sys.stdout.write("COURSE locator:"+c.location.__str__()+"\n")
            sys.stdout.write("COURSE id:"+c.id.__str__()+"\n")
            # Retrieves all video blocks from the course in published branch
            for branch in [ ModuleStoreEnum.RevisionOption.published_only, ModuleStoreEnum.RevisionOption.draft_only ]:
                sys.stdout.write("\tBRANCH:"+branch.__str__()+"\n")
                course_locator = split_store._map_revision_to_branch(CourseKey.from_string(c.id.__str__()), revision=branch)
                sys.stdout.write("\t\tPUB:"+course_locator.__str__()+"\n")
                course = split_store._lookup_course(course_locator)
                sys.stdout.write("\t\tcourse.course_key.branch="+course.course_key.branch+"\n")
                sys.stdout.write("\t\tcourse.course_key.version_guid="+course.course_key.version_guid.__str__()+"\n")
                items = {}
                for h, b in course.structure['blocks'].items():
                    if split_store._block_matches(b, {"block_type":"video"}) and b.fields.get("edx_video_id",None):
                        sys.stdout.write("\t\tBLOCK_ID:"+h.id+"\n")
                        sys.stdout.write("\t\tb.fields.edx_video_id='"+b.fields.get("edx_video_id")+"'\n")
                        sys.stdout.write("\t\tb.fields.html5_sources.length="+str(len(b.fields.get("html5_sources",[])))+"\n")
                        sys.stdout.write("\t\tb.fields.youtube_id_1_0='"+b.fields.get("youtube_id_1_0","")+"'\n")
                        if len(b.fields.get("html5_sources",[])) > 0:
                            for i in range(0, len(b.fields.get("html5_sources"))):
                                sys.stdout.write("\t\tvalue.fields.html5_sources[{}]=".format(i)+b.fields.get("html5_sources")[i]+"\n")
                        # whether there is a Vimeo video associated with the block's edx_video_id
                        if EolVimeoVideo.objects.filter(edx_video_id=b.fields.get("edx_video_id"), course_key=c.id.__str__()).exists():
                            # retrieves the corresponding Vimeo video
                            video_vimeo = EolVimeoVideo.objects.get(edx_video_id=b.fields.get("edx_video_id"), course_key=c.id.__str__())
                            # vimeo id
                            vimeo_id = video_vimeo.vimeo_video_id
                            if not vimeo_id:
                                sys.stdout.write(self.style.WARNING("\t\t'{}' video not created in vimeo".format(b.fields.get("edx_video_id")))+"\n")
                                continue
                            sys.stdout.write("\t\tvimeo_id='"+vimeo_id+"'\n")
                            # vimeo url
                            video_vimeo_url = video_vimeo.url_vimeo
                            if not video_vimeo_url:
                                sys.stdout.write(self.style.WARNING("\t\t'{}' video not uploaded or not retrieved".format(b.fields.get("edx_video_id")))+"\n")
                                continue
                            sys.stdout.write("\t\tvideo_vimeo_url='"+video_vimeo_url+"'\n")
                            # Check if the URL is in HLS format
                            try:
                                hls_vimeo_id = check_vimeo_url(video_vimeo_url)
                                sys.stdout.write("\t\thls format\n")
                            except:
                                sys.stderr.write(self.style.ERROR("ERROR: mod vimeo urls haven't been migrated")+"\n")
                                exit(-1)
                            # update xblock
                            b.fields["youtube_id_1_0"] = ""
                            b.fields["html5_sources"] = [video_vimeo_url]
                            b.fields["edx_video_id"] = ""
                            items[h] = b
                        else:
                            sys.stderr.write(self.style.WARNING("\t\tno vimeo video associated")+"\n")
                # check if course version has migrated video blocks
                if len(items.keys()) > 0:
                    # generate new structure
                    new_structure = copy.deepcopy(course.structure)
                    for h in items:
                        new_structure["blocks"][h] = items[h]
                    # update structure into db
                    sys.stdout.write("\tUPDATING "+course.course_key.__str__()+"...")
                    if not dry_run:
                        query = {"_id": new_structure["_id"]}
                        split_store.db_connection.structures.replace_one(query,structure_to_mongo(new_structure), upsert=False,)
                        # update course structure cache
                        cache = CourseStructureCache()
                        cache.set(new_structure["_id"], new_structure, course.course_key)
                        sys.stdout.write("DONE\n")
                        sys.stdout.write(self.style.SUCCESS("\tUPDATED "+course.course_key.__str__())+"\n")
                    else:
                        sys.stdout.write("SIMULATED\n")

        if dry_run:
            sys.stdout.write(self.style.WARNING('No writes performed. The database was not modified.')+"\n")
        else:
            sys.stdout.write(self.style.SUCCESS('Migration completed successfully.')+"\n")
