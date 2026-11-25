"""Unimplemented model training cannot fabricate evaluation or fit evidence."""
import copy
import unittest

from app.modules.predictive.models.calibrated_conversion_model import CalibratedConversionModel


class PredictiveTrainingTruthTests(unittest.TestCase):
    def test_empty_dataset_cannot_produce_evaluation_metrics(self):
        model=CalibratedConversionModel()
        with self.assertRaises(NotImplementedError):
            model.train([],[])

    def test_labels_cannot_turn_fixed_weights_into_claimed_training(self):
        for labels in [[0.,0.],[1.,1.],[0.,1.]]:
            with self.subTest(labels=labels):
                model=CalibratedConversionModel()
                before=copy.deepcopy(model.serialize())
                with self.assertRaises(NotImplementedError):
                    model.train([{'lead_id':'synthetic-1'},{'lead_id':'synthetic-2'}],labels)
                self.assertEqual(model.serialize(),before)

    def test_misaligned_dataset_cannot_report_perfect_calibration(self):
        model=CalibratedConversionModel()
        with self.assertRaises(NotImplementedError):
            model.train([{'lead_id':'synthetic-only'}],[])
