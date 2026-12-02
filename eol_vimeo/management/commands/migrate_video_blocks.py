"""
Remove the edx_video_id field from video blocks linked to an EolVimeo object, so they stop resolving their sources through edxval and use the html5_sources field:
    python manage.py lms --settings=prod.production migrate_remove_edxvideoid_from_videoblocks --dry_run
    python manage.py lms --settings=prod.production migrate_remove_edxvideoid_from_videoblocks
"""
# Python Standard Libraries
import copy
import csv
import logging
import os
import re
import time

# Installed packages (via pip)
from django.core.management.base import BaseCommand, CommandError
from opaque_keys.edx.keys import CourseKey

# Edx dependencies
from django.contrib.auth.models import User
from xmodule.modulestore.django import modulestore
from xmodule.modulestore import ModuleStoreEnum
from xmodule.modulestore.split_mongo.mongo_connection import structure_to_mongo, CourseStructureCache

# Internal project dependencies
from eol_vimeo.models import EolVimeoVideo

logger = logging.getLogger(__name__)

def check_vimeo_url(url):
    vimeo_id_re = re.compile(r"^https:\/\/player\.vimeo\.com\/external\/(\d+)\.m3u8")
    m = vimeo_id_re.search(url)
    return True if m.group(1) else False

class Command(BaseCommand):
    help = 'Remove edx_video_id from video blocks linked to EolVimeo objects'

    def add_arguments(self, parser):
        parser.add_argument('--dry_run', action='store_true')

    def handle(self, *args, **options):
        dry_run = options['dry_run']

        mode = 'DRY RUN' if dry_run else 'REAL EXECUTION'
        self.stdout.write('=== migrate_remove_edxvideoid_from_videoblocks [{}] ==='.format(mode))

        errors = skipped = []

        # split_draft store
        split_store = modulestore()._verify_modulestore_support(None, "get_course_summaries")
        logger.info("split_store="+split_store.__str__())
        # Get all courses
        for c in split_store.get_course_summaries():
            logger.info("COURSE locator:"+c.location.__str__())
            logger.info("COURSE id:"+c.id.__str__())
            # Retrieves all video blocks from the course in published branch
            for branch in [ ModuleStoreEnum.RevisionOption.published_only, ModuleStoreEnum.RevisionOption.draft_only ]:
                logger.info("BRANCH:"+branch.__str__())
                course_locator = split_store._map_revision_to_branch(CourseKey.from_string(c.id.__str__()), revision=branch)
                logger.info("PUB:"+course_locator.__str__())
                course = split_store._lookup_course(course_locator)
                logger.info("course.course_key.branch="+course.course_key.branch)
                logger.info("course.course_key.version_guid="+course.course_key.version_guid.__str__())
                items = {}
                for h in course.structure['blocks']:
                    b = course.structure['blocks'][h]
                    #logger.info("b definition location="+b.location)
                    if split_store._block_matches(b, {"block_type":"video"}) and b.fields.get("edx_video_id",None):
                        logger.info("BLOCK_ID:"+h.id)
                        logger.info("b.fields.edx_video_id='"+b.fields.get("edx_video_id")+"'")
                        logger.info("b.fields.html5_sources.length="+str(len(b.fields.get("html5_sources",[]))))
                        logger.info("b.fields.youtube_id_1_0='"+b.fields.get("youtube_id_1_0")+"'")
                        if len(b.fields.get("html5_sources",[])) > 0:
                            for i in range(0, len(b.fields.get("html5_sources"))):
                                logger.info("value.fields.html5_sources[%n]=".format(i)+b.fields.get("html5_sources")[i])
                        # whether there is a Vimeo video associated with the block's edx_video_id
                        if EolVimeoVideo.objects.filter(edx_video_id=b.fields.get("edx_video_id"), course_key=c.id.__str__()).exists():
                            # retrieves the corresponding Vimeo video
                            video_vimeo = EolVimeoVideo.objects.get(edx_video_id=b.fields.get("edx_video_id"), course_key=c.id.__str__())
                            # vimeo id
                            vimeo_id = video_vimeo.vimeo_video_id
                            if not vimeo_id:
                                self.stdout.write('"%s" video no creado en vimeo'.format(b.fields.get("edx_video_id")))
                                continue
                            logger.info("vimeo_id='"+vimeo_id+"'")
                            # vimeo url
                            video_vimeo_url = video_vimeo.url_vimeo
                            if not video_vimeo_url:
                                logger.info('"%s" video no subido o no recuperado'.format(b.edx_video_id))
                                continue
                            logger.info("video_vimeo_url='"+video_vimeo_url+"'")
                            # Check if the URL is in HLS format
                            try:
                                hls_vimeo_id = check_vimeo_url(video_vimeo_url)
                                logger.info('hls format')
                            except:
                                logger.error('ERROR: no se han migrado las urls del mod vimeo')
                                self.stdout.write(self.style.ERROR('ERROR: no se han migrado las urls del mod vimeo'))
                                exit(-1)
                            # update xblock
                            b.fields["youtube_id_1_0"] = ""
                            b.fields["html5_sources"] = [video_vimeo_url]
                            b.fields["edx_video_id"] = ""
                            items[h] = b
                        else:
                            logger.warn('no vimeo video associated')
                # check if course version has migrated video blocks
                if len(items.keys()) > 0:
                    # generate new structure
                    new_structure = copy.deepcopy(course.structure)
                    for h in items:
                        new_structure["blocks"][h] = items[h]
                    # update structure into db
                    logger.info("UPDATING "+course.course_key.__str__()+"...")
                    if not dry_run:
                        query = {"_id": new_structure["_id"]}
                        split_store.db_connection.structures.replace_one(query,structure_to_mongo(new_structure), upsert=False,)
                        # update course structure cache
                        cache = CourseStructureCache()
                        cache.set(new_structure["_id"], new_structure, course.course_key)
                        logger.info("DONE")
                        self.stdout.write(self.style.SUCCESS("UPDATED "+course.course_key.__str__()+"..."))
                    else:
                        logger.info("SIMULATED")
        # csv_file.close()
        # skipped = no_response + no_hls + too_long
        # self.stdout.write('=== Summary ===')
        # self.stdout.write('  {}: {}'.format('Would update' if dry_run else 'Updated', updated))
        # self.stdout.write('  No changes (URL changed concurrently): {}'.format(unchanged))
        # self.stdout.write('  Omitted: {} (no response={}, no HLS={}, too long={})'.format(skipped, no_response, no_hls, too_long))
        # self.stdout.write('  Errors: {}'.format(errors))

        if dry_run:
            self.stdout.write(self.style.SUCCESS('[DRY RUN] No writes performed. The database was not modified.'))
        elif errors or skipped:
            self.stdout.write(self.style.WARNING('Migration completed with comments. Review the specified records. Re-running will retry only pending blocks.'))
        else:
            self.stdout.write(self.style.SUCCESS('Migration completed successfully.'))
